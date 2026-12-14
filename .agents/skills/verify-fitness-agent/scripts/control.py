"""Instância descartável do Stride e provas de persistência, sem acessar dados pessoais."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen
import uuid

ROOT = Path(__file__).resolve().parents[4]
RUNS = ROOT / '.verification-runs'
sys.path.insert(0, str(ROOT))


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def run_dir(value):
    path = Path(value).resolve()
    if path.parent != RUNS.resolve() or not path.name.startswith('run-'):
        raise ValueError('Use somente um diretório run-* criado por este helper em .verification-runs.')
    return path


def manifest(path):
    data = json.loads((path / 'instance.json').read_text(encoding='utf-8'))
    if Path(data['db']).resolve() != path / 'scratch' / 'verification.sqlite':
        raise ValueError('O banco não corresponde ao diretório descartável desta execução.')
    if data['url'] != f"http://127.0.0.1:{data['port']}":
        raise ValueError('Endereço de instância inválido.')
    return data


def get(data, endpoint):
    with urlopen(data['url'] + endpoint, timeout=5) as response:
        return json.load(response)


def start():
    RUNS.mkdir(exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix='run-', dir=RUNS)).resolve()
    (path / 'scratch').mkdir()
    (path / 'evidence').mkdir()
    write_json(path / 'fixture.json', {
        'routine': 'VERIFICATION ONLY - UI persistence', 'date': '2026-10-01',
        'exercise': 'Hammer curl', 'load_convention': 'Weight per dumbbell',
        'sets': [{'load_kg': 6.5, 'reps': 10, 'rir': 0},
                 {'load_kg': 7, 'reps': 8, 'rir': None}],
        'notes': 'FICTITIOUS VERIFICATION DATA. Disposable database only.',
        'expected_origin': 'real',
        'origin_note': 'The real UI contract is exercised in a disposable DB. These are NOT personal workouts.'})
    log = path / 'server.log'
    with log.open('w', encoding='utf-8') as stream:
        process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '_serve', '--run', str(path)],
                                   cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    deadline = time.monotonic() + 20
    try:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError('Servidor de teste encerrou. Consulte ' + str(log))
            if (path / 'instance.json').exists():
                try:
                    result = doctor(path)
                    if result['sessions'] == 0 and result['routines'] == 0:
                        return {'run': str(path), **result}
                except (OSError, ValueError):
                    pass
            time.sleep(0.1)
        raise RuntimeError('Servidor não ficou pronto em 20 segundos. Consulte ' + str(log))
    except BaseException:
        (path / 'stop.request').write_text('stop', encoding='utf-8')
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.terminate()  # Apenas o processo que este start acabou de criar.
        raise


def serve(path):
    import uvicorn
    from fitness_agent.api import create_app
    db = path / 'scratch' / 'verification.sqlite'
    frontend = ROOT / 'frontend' / 'dist'
    if not (frontend / 'index.html').is_file():
        raise RuntimeError('Compile frontend antes de iniciar a verificação.')
    sock = socket.socket()
    sock.bind(('127.0.0.1', 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    app = create_app(db_path=db, frontend_dir=frontend, start_worker=False, port=port)
    # Identidade de execução no cabeçalho, sem endpoints de gravação exclusivos de teste.
    identity = uuid.uuid4().hex

    @app.middleware('http')
    async def instance_identity(request, call_next):
        response = await call_next(request)
        response.headers['X-Verification-Instance'] = identity
        return response

    data = {'pid': os.getpid(), 'port': port, 'url': f'http://127.0.0.1:{port}',
            'db': str(db), 'identity': identity, 'worker': False,
            'frontend_index_sha256': hashlib.sha256((frontend / 'index.html').read_bytes()).hexdigest()}
    write_json(path / 'instance.json', data)
    server = uvicorn.Server(uvicorn.Config(app, log_level='warning', proxy_headers=False,
                                         access_log=False, timeout_graceful_shutdown=3))

    def watch_stop():
        while not server.should_exit:
            if (path / 'stop.request').exists():
                server.should_exit = True
                return
            time.sleep(0.1)

    threading.Thread(target=watch_stop, daemon=True).start()
    try:
        server.run(sockets=[sock])
    finally:
        sock.close()
        (path / 'stopped').write_text('server exited', encoding='utf-8')


def doctor(path):
    data = manifest(path)
    with urlopen(data['url'] + '/api/health', timeout=5) as response:
        if response.headers.get('X-Verification-Instance') != data['identity']:
            raise RuntimeError('A porta pertence a outra instância. Não dirigir este navegador.')
        health = json.load(response)
    if health != {'service': 'fitness-agent', 'storage': 'sqlite', 'api': 'fastapi'}:
        raise RuntimeError('Health inesperado.')
    state = get(data, '/api/state')
    token = get(data, '/api/token')
    if not isinstance(token.get('token'), str) or not token['token']:
        raise RuntimeError('Token local indisponível.')
    current_build = hashlib.sha256((ROOT / 'frontend/dist/index.html').read_bytes()).hexdigest()
    if current_build != data['frontend_index_sha256']:
        raise RuntimeError('O build mudou durante a verificação. Inicie outra execução.')
    result = {'url': data['url'], 'isolated_db': data['db'], 'worker': data['worker'],
              'sessions': len(state['sessions']), 'routines': len(state['routines']), 'identity_verified': True}
    write_json(path / 'evidence' / 'doctor.json', result)
    return result


def snapshot(path, name):
    data = manifest(path)
    result = {'state': get(data, '/api/state'), 'history': get(data, '/api/history'),
              'analyses': get(data, '/api/analyses')}
    write_json(path / 'evidence' / (name + '.json'), result)
    return result


def verify(path):
    data = manifest(path)
    fixture = json.loads((path / 'fixture.json').read_text(encoding='utf-8'))
    state = get(data, '/api/state')
    with closing(sqlite3.connect(Path(data['db']).as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        sessions = [dict(r) for r in db.execute('SELECT * FROM sessions ORDER BY id')]
        exercises = [dict(r) for r in db.execute('SELECT * FROM exercises ORDER BY position')]
        sets = [dict(r) for r in db.execute('SELECT * FROM work_sets ORDER BY position')]
        queue = [dict(r) for r in db.execute('SELECT id,status,session_key FROM workout_analyses')]
    checks = {
        'one_session_sqlite': len(sessions) == 1,
        'one_exercise_sqlite': len(exercises) == 1,
        'exact_date_and_name': len(sessions) == 1 and sessions[0]['performed_on'] == fixture['date'] and sessions[0]['routine'] == fixture['routine'],
        'exercise_and_convention': len(exercises) == 1 and exercises[0]['name'].casefold() == fixture['exercise'].casefold() and exercises[0]['load_convention'] == fixture['load_convention'],
        'exact_sets_null_and_zero_preserved': [{k: s[k] for k in ('load_kg', 'reps', 'rir')} for s in sets] == fixture['sets'],
        'one_session_api': len(state['sessions']) == 1,
        'api_matches_sqlite': len(state['sessions']) == 1 and [{k: s[k] for k in ('load_kg', 'reps', 'rir')} for s in state['sessions'][0]['exercises'][0]['sets']] == fixture['sets'],
        'analysis_queued_not_executed': len(queue) == 1 and queue[0]['status'] == 'queued',
    }
    result = {'checks': checks, 'sessions': sessions, 'exercises': exercises, 'sets': sets,
              'queue': queue, 'scope': 'UI persistence only. Ollama not executed. Synthetic data in disposable DB.'}
    write_json(path / 'evidence' / 'sqlite-proof.json', result)
    if not all(checks.values()):
        raise RuntimeError('Persistência divergente. Consulte sqlite-proof.json; não enfraquecer a fixture.')
    return {'passed': len(checks), 'evidence': str(path / 'evidence' / 'sqlite-proof.json')}


def stop(path):
    data = manifest(path)
    if not (path / 'stopped').exists():
        doctor(path)
        (path / 'stop.request').write_text('stop', encoding='utf-8')
        deadline = time.monotonic() + 15
        while not (path / 'stopped').exists() and time.monotonic() < deadline:
            time.sleep(0.1)
        if not (path / 'stopped').exists():
            raise RuntimeError('Encerramento não confirmado; banco mantido para diagnóstico.')
    # A remoção fica estritamente no scratch desta execução; provas ficam em evidence.
    scratch = (path / 'scratch').resolve()
    if scratch.parent != path or scratch.name != 'scratch' or scratch.is_symlink():
        raise ValueError('Scratch fora da execução autorizada.')
    if scratch.exists():
        shutil.rmtree(scratch)
    result = {'stopped': True, 'scratch_removed': not scratch.exists(),
              'evidence_preserved': (path / 'evidence').is_dir(), 'url': data['url']}
    write_json(path / 'evidence' / 'cleanup.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['start', 'doctor', 'snapshot', 'verify', 'stop', '_serve'])
    parser.add_argument('--run', help='Diretório absoluto retornado por start')
    parser.add_argument('--name', default='api-snapshot', choices=['before', 'after', 'after-reload', 'api-snapshot'])
    args = parser.parse_args()
    if args.command == 'start':
        result = start()
    else:
        if not args.run:
            parser.error('--run é obrigatório para este comando')
        path = run_dir(args.run)
        result = {'doctor': doctor, 'snapshot': lambda p: snapshot(p, args.name),
                  'verify': verify, 'stop': stop, '_serve': serve}[args.command](path)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
