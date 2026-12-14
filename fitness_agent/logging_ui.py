"""Entrada local: anotação -> prévia validada -> confirmação explícita."""
import json
import re
import unicodedata
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import mimetypes
from urllib.parse import unquote, urlsplit

from .storage import PERSONAL_DB, _validate_session
from .tracker_storage import initialize_tracker
from .profile import initialize_profile
from .api_service import ApiService


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text.lower())
                   if unicodedata.category(c) != 'Mn')


def parse_note(text, confirmed_date='', confirmed_routine=''):
    """Lê o formato numerado do Notes, sem preencher dados ausentes."""
    if not isinstance(text, str) or not text.strip() or len(text) > 50000:
        raise ValueError('Cole a anotação do treino (até 50 mil caracteres).')


    if re.search(r'\b(?:simulad[oa]s?|fictici[oa]s?)\b|\bnao realizado\b|\bnao incluir no historico real\b', normalized(text)):
        raise ValueError(
            'Esta anotação indica dados simulados, fictícios ou treino não realizado. '
            'Esta tela aceita somente treinos reais realizados. '
            'Nenhuma prévia foi criada e nenhum treino foi salvo. '
            'Para testar a tela sem gravar, use um treino real e pare na prévia.'
        )
    dates = re.findall(r'(?im)^\s*Data\s*:\s*(\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})\s*$', text)
    if len(set(dates)) > 1:
        raise ValueError('Há mais de uma data na anotação. Cole um treino por vez.')
    if confirmed_date:
        day = date.fromisoformat(confirmed_date).isoformat()
    elif dates:
        value = dates[0]
        day = date.fromisoformat(value if '-' in value else '-'.join(reversed(value.split('/')))).isoformat()
    else:
        raise ValueError('Informe a data no campo da tela ou na anotação: Data: DD/MM/AAAA.')
    header = re.search(r'(?im)^\s*TREINO\s+(.+?)\s*$', text)
    routine = confirmed_routine.strip() or (header.group(1).strip() if header else '')
    if not routine:
        raise ValueError('Informe a ficha no campo da tela ou use um título como TREINO A — SUPERIORES.')
    exercises, current, errors = [], None, []
    for line_number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        heading = re.fullmatch(r'\d+[.)]\s+(.+)', line)
        if heading:
            current = {'name': heading.group(1).strip(), 'load_convention': 'Não informada', 'sets': []}
            exercises.append(current)
        elif normalized(line) in ('cardio', 'observacoes'):
            current = None
        elif re.match(r'(?i)^Carga\s*:', line) and current is not None:
            convention = line.split(':', 1)[1].strip()
            current['load_convention'] = convention or 'Não informada'
        elif re.match(r'(?i)^S\d+\s*:', line):
            match = re.fullmatch(
                r'S(\d+)\s*:\s*(\d+(?:[.,]\d+)?)\s*kg\s*\|\s*(\d+)\s*reps?'
                r'(?:\s*\|\s*RIR\s*(\d+(?:[.,]\d+)?|\?|N/?A|desconhecido))?\s*', line, re.I)
            if current is None or match is None:
                errors.append(f'Linha {line_number}: não consegui ler a série. Use S1: 70 kg | 10 reps | RIR 1. RIR pode ser omitido.')
                continue
            number, load, reps, rir = match.groups()
            if int(number) != len(current['sets']) + 1:
                errors.append(f'{current["name"]}: confira a sequência das séries na linha {line_number}.')
            current['sets'].append({'load_kg': float(load.replace(',', '.')), 'reps': int(reps),
                                    'rir': float(rir.replace(',', '.')) if rir and re.fullmatch(r'\d+(?:[.,]\d+)?', rir) else None})
        elif re.search(r'(?i)\b(?:kg|reps|rir)\b', line) and not re.match(r'(?i)^(?:Carga\s*:|Alvo\s*:|\d+\s*[×x])', line):

            errors.append(f'Linha {line_number}: formato de resultado não reconhecido. Ajuste a linha antes de salvar.')
    for exercise in exercises:
        if not exercise['sets']:
            errors.append(f'{exercise["name"]}: não há séries reconhecidas.')
    if errors:
        raise ValueError('\n'.join(errors))
    session = {'date': day, 'routine': routine, 'origin': 'real',
               'notes': 'Anotação original confirmada pelo usuário na tela. Séries por braço não são duplicadas automaticamente.\n\n' + text.strip(),
               'exercises': exercises}
    _validate_session(session)
    warnings = [f'{e["name"]}: convenção de carga não informada.' for e in exercises if e['load_convention'] == 'Não informada']
    if re.search(r'(?i)\b(?:por bra[çc]o|D/E)\b', text):
        warnings.append('Séries por braço foram mantidas como anotadas, sem multiplicar por dois. Resultados D/E diferentes precisam de exercícios separados nesta versão.')
    if confirmed_date and dates:
        warnings.append('A data do campo prevalece sobre a anotação. Confira antes de salvar.')
    if re.search(r'(?im)^\s*CARDIO\s*$', text):
        warnings.append('Cardio e demais observações ficam nas notas originais, fora dos totais de séries.')
    return {'session': session, 'warnings': warnings}


class LogServer(ThreadingHTTPServer):
    def __init__(self, address, db_path=PERSONAL_DB, frontend_dir=None):
        self.db_path = Path(db_path)
        initialize_tracker(self.db_path)
        initialize_profile(self.db_path)
        self.frontend_dir = Path(frontend_dir).resolve() if frontend_dir else None
        self.service = ApiService(self.db_path)
        self.token = self.service.token
        super().__init__(address, LogHandler)


class LogHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, value, html=False):
        body = value.encode('utf8') if html else json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8' if html else 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'

    def do_GET(self):
        if not self.valid_host():
            return self.reply(403, {'error': 'Endereço local inválido.'})
        if self.path == '/api/health':
            return self.reply(200, {'service': 'fitness-agent', 'storage': 'sqlite'})
        if self.path == '/api/token':
            return self.reply(200, {'token': self.server.token})
        if self.path == '/api/profile':
            return self.reply(200, self.server.service.profile())
        if self.path == '/api/analyses':
            return self.reply(200, self.server.service.analyses())
        if self.path == '/api/proposals':
            return self.reply(200, self.server.service.proposals())
        if self.path == '/api/state':
            return self.reply(200, self.server.service.state())
        if self.server.frontend_dir and not self.path.startswith('/api/'):
            relative = unquote(urlsplit(self.path).path).lstrip('/') or 'index.html'
            target = (self.server.frontend_dir / relative).resolve()
            if not target.is_relative_to(self.server.frontend_dir) or not target.is_file():
                return self.reply(404, {'error': 'Arquivo não encontrado.'})
            body = target.read_bytes()
            self.send_response(200)
            self.send_header('Content-Type', mimetypes.guess_type(str(target))[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == '/':
            page = Path(__file__).with_name('log.html').read_text(encoding='utf8')
            return self.reply(200, page.replace('__TOKEN__', self.server.token), html=True)
        if self.path == '/api/history':
            return self.reply(200, self.server.service.history())
        return self.reply(404, {'error': 'Página não encontrada.'})

    def do_POST(self):
        if not self.valid_host() or self.headers.get('X-Log-Token') != self.server.token:
            return self.reply(403, {'error': 'Reabra a página local para continuar.'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 200000:
                raise ValueError('Anotação muito grande ou vazia.')
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise ValueError('Pedido inválido.')
            if self.path == '/api/profile':
                return self.reply(200, self.server.service.update_profile(data.get('profile'), data.get('confirmed')))
            if self.path == '/api/analyses/retry':
                return self.reply(200, self.server.service.retry(data.get('id')))
            if self.path == '/api/proposals/decision':
                return self.reply(200, self.server.service.decision(data.get('id'), data.get('decision')))
            if self.path == '/api/state':
                return self.reply(200, self.server.service.command(data))
            if self.path == '/api/ask':
                question = data.get('question')
                if not isinstance(question, str) or not question.strip() or len(question) > 10000:
                    raise ValueError('Escreva uma pergunta de até 10 mil caracteres.')
                from .agent import run_agent
                result = run_agent(question, self.server.db_path, verbose=False, origin='real')
                return self.reply(200, result)
            if self.path == '/api/preview':
                return self.reply(200, self.server.service.preview(data.get('text'), data.get('date', ''), data.get('routine', '')))
            if self.path == '/api/save':
                return self.reply(200, self.server.service.save(data.get('draft_id'), data.get('confirmed')))
            return self.reply(404, {'error': 'Operação não encontrada.'})
        except (ValueError, TypeError, KeyError) as exc:
            self.reply(400, {'error': str(exc)})
        except RuntimeError as exc:
            self.reply(503, {'error': str(exc)})
        except Exception:
            self.reply(500, {'error': 'Não foi possível concluir. Seu texto permanece na tela. Tente novamente.'})


def serve(port=8765, open_browser=True, db_path=PERSONAL_DB):
    """Entrada CLI compatível, agora atendida pela API FastAPI."""
    try:
        from .api import serve as serve_api
    except ImportError as exc:
        raise RuntimeError('Dependências da API ausentes. Use .venv\\Scripts\\python.exe e instale requirements-dev.txt.') from exc
    return serve_api(port=port, open_browser=open_browser, db_path=db_path)
