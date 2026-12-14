"""FastAPI: rotas HTTP e ciclo de vida. Regras de treino ficam fora do transporte."""
import json
import logging
import mimetypes
import re
import secrets
import socket
from uuid import uuid4
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import unquote

from fastapi import Depends, FastAPI, Request, Query
from fastapi.security import APIKeyHeader
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from .analysis import AnalysisWorker
from .api_service import ApiService
from .storage import PERSONAL_DB
from .tracker_contract import CommandInput, TrainingState

logger = logging.getLogger('fitness_agent.api')
MAX_BODY = 200000
CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"


def validate_private_host(host):
    """Um hostname Tailscale explícito; não autoriza curingas nem endereços públicos."""
    if host is None:
        return None
    label = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
    if not isinstance(host, str) or len(host) > 253 or not re.fullmatch(rf'{label}(?:\.{label})+\.ts\.net', host):
        raise ValueError('Informe o hostname Tailscale completo, sem https://, porta ou caminho.')
    return host


class LocalBoundary:
    """Mesmo limite local/token de antes; mede o corpo inclusive em envio por chunks."""
    def __init__(self, app, service, port, private_host=None):
        self.app, self.service, self.port = app, service, port
        self.private_host = private_host

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        original_send = send
        async def secure_send(message):
            if message['type'] == 'http.response.start':
                csp = CSP
                if scope['path'] == '/docs':

                    csp = ("default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                           "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
                           "img-src 'self' data: https://fastapi.tiangolo.com; frame-ancestors 'none'; base-uri 'none'")
                message['headers'] = [*message.get('headers', []),
                    (b'cache-control', b'no-store'), (b'x-content-type-options', b'nosniff'),
                    (b'content-security-policy', csp.encode())]
            await original_send(message)
        send = secure_send
        headers = {k.decode('latin1').lower(): v.decode('latin1') for k, v in scope['headers']}
        port = self.port if self.port is not None else scope['server'][1]
        allowed_hosts = {f'127.0.0.1:{port}'}
        if self.private_host:
            allowed_hosts.update((self.private_host, self.private_host + ':443', f'{self.private_host}:{port}'))
        if headers.get('host') not in allowed_hosts:
            return await JSONResponse({'error': 'Endereço local inválido.'}, status_code=403)(scope, receive, send)
        if scope['method'] == 'POST':
            token = headers.get('x-log-token', '')
            if not secrets.compare_digest(token.encode(), self.service.token.encode()):
                return await JSONResponse({'error': 'Reabra a página local para continuar.'}, status_code=403)(scope, receive, send)
            try:
                size = int(headers.get('content-length', '0'))
            except ValueError:
                size = -1
            if size < 0 or size > MAX_BODY:
                return await JSONResponse({'error': 'Anotação muito grande ou vazia.'}, status_code=400)(scope, receive, send)
            body = bytearray()
            while True:
                message = await receive()
                if message['type'] == 'http.disconnect':
                    return
                chunk = message.get('body', b'')
                if len(body) + len(chunk) > MAX_BODY:
                    return await JSONResponse({'error': 'Anotação muito grande ou vazia.'}, status_code=400)(scope, receive, send)
                body.extend(chunk)
                if not message.get('more_body') and not body:
                    return await JSONResponse({'error': 'Anotação muito grande ou vazia.'}, status_code=400)(scope, receive, send)
                if not message.get('more_body'):
                    break
            original_receive = receive
            replayed = False
            async def replay():
                nonlocal replayed
                if replayed:
                    return await original_receive()
                replayed = True
                return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
            receive = replay
        await self.app(scope, receive, send)


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra='ignore')


class ErrorOutput(BaseModel):
    error: str


class ProfileInput(Input):
    profile: dict
    confirmed: bool = False


class MeasurementInput(Input):
    kind: Literal['weight', 'waist']
    date: str
    value: float


class BodyMeasurementInput(MeasurementInput):
    location: str = 'umbigo'
    protocol: str = ''
    confirmed: bool = False
    expected: str | None = None


class IdInput(Input):
    id: int


class DecisionInput(IdInput):
    decision: Literal['approve', 'reject', 'undo']


class AskInput(Input):
    question: str = Field(min_length=1, max_length=10000)


class JhonyReviewImportInput(Input):
    text: str = Field(min_length=1, max_length=60000)


class PreviewInput(Input):
    text: str = Field(min_length=1, max_length=50000)
    date: str = ''
    routine: str = ''


class SaveInput(Input):
    draft_id: str
    confirmed: bool = False


local_token = APIKeyHeader(name='X-Log-Token', scheme_name='LocalSessionToken', auto_error=False,
                          description='Obtenha o token em GET /api/token. Válido somente nesta instância local.')


def create_app(db_path=PERSONAL_DB, frontend_dir=None, *, start_worker=True, port=None, private_host=None, cycle_notifier=None):
    """Factory sem banco aberto na importação; testes injetam banco e desligam IA."""
    service = ApiService(db_path)
    private_host = validate_private_host(private_host)
    frontend = Path(frontend_dir).resolve() if frontend_dir else None

    @asynccontextmanager
    async def lifespan(app):
        service.initialize(cycle_notifier=cycle_notifier)
        worker = AnalysisWorker(service.db_path) if start_worker else None
        app.state.worker = worker
        if worker:
            worker.start()
        try:
            yield
        finally:
            if worker:
                worker.stop.set()
                worker.thread.join(timeout=2)

    app = FastAPI(title='Fitness Agent API', version='0.2.0', lifespan=lifespan, redoc_url=None,
                  responses={code: {'model': ErrorOutput} for code in (400, 403, 503)})
    app.state.service = service
    app.add_middleware(LocalBoundary, service=service, port=port, private_host=private_host)
    original_openapi = app.openapi
    def openapi():
        schema = original_openapi()
        for route in schema['paths'].values():
            if 'post' in route:

                route['post']['responses'].pop('422', None)
        return schema
    app.openapi = openapi

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        location = '.'.join(str(v) for v in exc.errors()[0]['loc'])
        return JSONResponse({'error': f'Pedido inválido: confira {location} e os tipos dos valores.'}, status_code=400)

    @app.exception_handler(ValueError)
    @app.exception_handler(TypeError)
    @app.exception_handler(KeyError)
    async def invalid_data(request, exc):
        return JSONResponse({'error': str(exc)}, status_code=400)

    @app.exception_handler(RuntimeError)
    async def unavailable(request, exc):
        return JSONResponse({'error': str(exc)}, status_code=503)

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        message = 'Página não encontrada.' if exc.status_code == 404 else 'Método não permitido.'
        return JSONResponse({'error': message}, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(Exception)
    async def unexpected(request, exc):
        logger.exception('Falha não tratada na rota %s', request.url.path)
        return JSONResponse({'error': 'Não foi possível concluir. Seus dados salvos permanecem preservados.'}, status_code=500,
                            headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': CSP})

    @app.get('/api/health', tags=['Diagnóstico'])
    def health():
        return {'service': 'fitness-agent', 'storage': 'sqlite', 'api': 'fastapi'}

    @app.get('/api/token', tags=['Sessão local'])
    def token():
        return {'token': service.token}

    @app.get('/api/state', tags=['Treinos'], response_model=TrainingState, response_model_exclude_unset=True)
    def state():
        return service.state()

    @app.post('/api/state', tags=['Treinos'], dependencies=[Depends(local_token)],
              response_model=TrainingState, response_model_exclude_unset=True)
    def command(data: CommandInput):
        return service.command(data.model_dump(exclude_unset=True), cycle_notifier=cycle_notifier)

    @app.get('/api/history', tags=['Treinos'])
    def history():
        return service.history()

    @app.get('/api/profile', tags=['Perfil'])
    def profile():
        return service.profile()

    @app.get('/api/measurements', tags=['Perfil'])
    def measurements():
        return service.measurements()

    @app.post('/api/measurements', tags=['Perfil'], dependencies=[Depends(local_token)])
    def record_measurement(data: MeasurementInput):
        return service.record_measurement(data.kind, data.date, data.value)

    @app.post('/api/profile', tags=['Perfil'], dependencies=[Depends(local_token)])
    def update_profile(data: ProfileInput):
        return service.update_profile(data.profile, data.confirmed)

    @app.get('/api/nutrition', tags=['Nutrição'])
    def nutrition(reference: str | None = None):
        from .nutrition import report, day_value
        return report(service.db_path, reference=day_value(reference) if reference else None)

    @app.get('/api/nutrition/body-context', tags=['Nutrição'])
    def nutrition_body_context(reference: str | None = None):
        from .nutrition import body_measurement_context, day_value
        return body_measurement_context(service.db_path, reference=day_value(reference) if reference else None)

    @app.post('/api/nutrition/profile', tags=['Nutrição'], dependencies=[Depends(local_token)])
    def nutrition_profile(data: ProfileInput):
        from .nutrition import save_nutrition_profile
        if not data.confirmed:
            raise ValueError('Confirme os dados antes de salvar o perfil nutricional.')
        with service.lock:
            return save_nutrition_profile(service.db_path, data.profile)

    @app.post('/api/nutrition/entries', tags=['Nutrição'], dependencies=[Depends(local_token)])
    def nutrition_entry(data: dict):
        from .nutrition import save_entry
        with service.lock:
            return save_entry(service.db_path, data)

    @app.post('/api/nutrition/measurement', tags=['Nutrição'], dependencies=[Depends(local_token)])
    def body_measurement(data: BodyMeasurementInput):
        from .nutrition import record_body_measurement
        payload = data.model_dump(exclude={'confirmed', 'expected'})
        if data.kind == 'weight':
            payload.pop('location')
        with service.lock:
            return record_body_measurement(service.db_path, payload, confirmed=data.confirmed, expected=data.expected)

    @app.get('/api/nutrition/export', tags=['Nutrição'])
    def nutrition_export():
        from .nutrition import export_data
        return JSONResponse(export_data(service.db_path),
                            headers={'Content-Disposition': 'attachment; filename="nutrition.json"'})

    @app.get('/api/weekly-reviews', tags=['Agente'])
    def weekly_reviews():
        from .weekly import list_weekly
        return list_weekly(service.db_path)

    @app.get('/api/analyses', tags=['Agente'])
    def analyses():
        return service.analyses()

    @app.get('/api/analyses/events', tags=['Agente'])
    async def analysis_events(request: Request, cursor: int = Query(default=0, ge=0, le=10**18)):
        from .analysis_events import stream_events
        raw = request.headers.get('last-event-id')
        if raw is not None:
            if not raw.isascii() or not raw.isdecimal() or len(raw) > 18:
                raise ValueError('Cursor de eventos inválido.')
            cursor = int(raw)
        return StreamingResponse(stream_events(service.db_path, request, cursor), media_type='text/event-stream',
                                 headers={'X-Accel-Buffering': 'no'})

    @app.post('/api/analyses/retry', tags=['Agente'], dependencies=[Depends(local_token)])
    def retry(data: IdInput):
        return service.retry(data.id)

    @app.get('/api/proposals', tags=['Propostas'])
    def proposals():
        return service.proposals()

    @app.get('/api/jhony-review/summary', tags=['Agente'])
    def jhony_summary(start_date: str, end_date: str):
        return service.jhony_history('period_summary', start_date, end_date)

    @app.get('/api/jhony-review/followups', tags=['Agente'])
    def jhony_followups(start_date: str, end_date: str):
        return service.jhony_history('intervention_followups', start_date, end_date)

    @app.get('/api/jhony-review', tags=['Agente'])
    def jhony_review():
        return service.jhony_review()

    @app.get('/api/jhony-review/import', tags=['Agente'])
    def jhony_import_status():
        return service.jhony_import_status()

    @app.post('/api/jhony-review/retry', tags=['Agente'], dependencies=[Depends(local_token)])
    def retry_jhony_review():
        status = service.jhony_import_status()
        if not status or status['status'] != 'rejected':
            raise ValueError('A revisão do ciclo não está aguardando uma nova tentativa.')
        if cycle_notifier is None:
            raise RuntimeError('O envio ao OpenBot não está configurado.')
        try:
            cycle_notifier(f'retry-{uuid4().hex}')
        except (OSError, ValueError) as error:
            raise RuntimeError('O OpenBot não recebeu a nova tentativa.') from error
        return {'message': 'Nova análise solicitada ao JHONY.'}

    @app.post('/api/jhony-review/import', tags=['Agente'], dependencies=[Depends(local_token)])
    def import_jhony_review(data: JhonyReviewImportInput):
        return service.import_jhony_review(data.text)

    @app.post('/api/jhony-review/submit', tags=['Agente'], dependencies=[Depends(local_token)])
    def submit_jhony_review(data: JhonyReviewImportInput):
        return service.import_jhony_review(data.text, automatic=True)

    @app.post('/api/proposals/decision', tags=['Propostas'], dependencies=[Depends(local_token)])
    def decision(data: DecisionInput):
        return service.decision(data.id, data.decision)

    @app.post('/api/ask', tags=['Agente'], dependencies=[Depends(local_token)])
    def ask(data: AskInput):
        return service.ask(data.question)

    @app.post('/api/preview', tags=['Importação por texto'], dependencies=[Depends(local_token)])
    def preview(data: PreviewInput):
        return service.preview(data.text, data.date, data.routine)

    @app.post('/api/save', tags=['Importação por texto'], dependencies=[Depends(local_token)])
    def save(data: SaveInput):
        return service.save(data.draft_id, data.confirmed)

    @app.get('/{path:path}', include_in_schema=False)
    def static(path: str):
        if path.startswith('api/'):
            raise HTTPException(404)
        if frontend:
            requested_path = unquote(path)
            target = (frontend / ('index.html' if requested_path in ('', 'app', 'app/') else requested_path)).resolve()
            if not target.is_relative_to(frontend) or not target.is_file():
                raise HTTPException(404)
            return FileResponse(target, media_type=mimetypes.guess_type(str(target))[0])
        if not path:
            page = Path(__file__).with_name('log.html').read_text(encoding='utf8')
            return HTMLResponse(page.replace('__TOKEN__', service.token))
        raise HTTPException(404)

    return app


def serve(port=8765, open_browser=True, db_path=PERSONAL_DB):
    import uvicorn
    frontend = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
    if not (frontend / 'index.html').is_file():
        raise RuntimeError('Frontend não compilado. Execute pnpm build na pasta frontend.')
    config = Path(__file__).resolve().parents[1] / 'remote-access.json'
    private_host = None
    if config.exists():
        settings = json.loads(config.read_text(encoding='utf-8'))
        if not isinstance(settings, dict) or set(settings) != {'tailscale_host'}:
            raise ValueError('remote-access.json deve conter somente tailscale_host.')
        private_host = validate_private_host(settings['tailscale_host'])
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(('127.0.0.1', port))
        sock.listen(128)
    except OSError:
        sock.close()
        from urllib.request import urlopen
        try:
            with urlopen(f'http://127.0.0.1:{port}/api/health', timeout=2) as response:
                same_app = json.load(response).get('service') == 'fitness-agent'
        except Exception:
            same_app = False
        if not same_app or not open_browser:
            raise
        import webbrowser
        webbrowser.open(f'http://127.0.0.1:{port}')
        return
    actual_port = sock.getsockname()[1]
    url = f'http://127.0.0.1:{actual_port}'
    app = create_app(db_path, frontend, port=actual_port, private_host=private_host)
    print(f'Fitness Agent (FastAPI): {url}\nBanco: {Path(db_path).resolve()}\nDocumentação: {url}/docs', flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(url)
    try:
        server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=actual_port,
                                              access_log=False, proxy_headers=False, workers=1))
        server.run(sockets=[sock])
    finally:
        sock.close()
