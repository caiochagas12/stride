"""Teste explícito HTTP → SQLite → Ollama → aprovação em bancos descartáveis."""
import argparse
import copy
import json
import sqlite3
import sys
import threading
import socket
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_planning
from fitness_agent.agent import ollama_chat, ollama_review
from fitness_agent.analysis import process_next, list_analyses
import uvicorn
from fitness_agent.api import create_app
from fitness_agent.planning import list_proposals
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import load_state


@contextmanager
def http_server(db_path):
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(('127.0.0.1', 0)); sock.listen(128)
    port = sock.getsockname()[1]
    app = create_app(db_path, start_worker=False, port=port)
    server = uvicorn.Server(uvicorn.Config(app, log_level='critical', access_log=False,
                                         proxy_headers=False, timeout_graceful_shutdown=3))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    def request(path, data=None, authorized=True):
        headers = {'Content-Type': 'application/json', 'X-Log-Token': app.state.service.token if authorized else 'invalid'}
        req = Request(f'http://127.0.0.1:{port}{path}',
                      data=json.dumps(data).encode() if data is not None else None, headers=headers)
        with urlopen(req, timeout=10) as response:
            return json.load(response)
    try:
        deadline = time.monotonic() + 10
        while not server.started:
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError('Servidor FastAPI de teste não iniciou.')
            time.sleep(0.01)
        yield request
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
        if thread.is_alive():
            raise RuntimeError('Servidor FastAPI de teste não encerrou.')


def history_rows(db_path):
    with closing(connect(db_path)) as db:
        return {table: [dict(row) for row in db.execute(f'SELECT * FROM {table} ORDER BY id')]
                for table in ('sessions', 'exercises', 'work_sets')}


def run_workflow(backend=ollama_chat, reviewer=ollama_review):
    fixture = test_planning.TestPlanning(); fixture.setUp()
    report = {'model': 'qwen3:4b', 'transport': 'fastapi', 'data': 'Synthetic disposable databases only.',
              'created_at': datetime.now(timezone.utc).isoformat(), 'checks': {}, 'model_responses': []}
    checks = report['checks']
    try:
        routine, first = fixture.fixture()
        routine['exercises'][0]['loadStepKg'] = 0.5
        for work_set in first['exercises'][0]['sets']:
            work_set['reps'] = 12
        with http_server(fixture.db) as request:
            request('/api/state', {'action': 'updateRoutine', 'routine': routine})
            request('/api/state', {'action': 'updateSession', 'session': first})
            second = copy.deepcopy(first); second.update(id='second', date='2026-10-02')
            request('/api/state', {'action': 'addSession', 'session': second})
            request('/api/state', {'action': 'addSession', 'session': second})
            checks['http_save_is_idempotent'] = len(request('/api/state')['sessions']) == 2
        before = load_state(fixture.db)
        original_rows = history_rows(fixture.db)
        def recording(function, phase):
            def call(messages, tools, model):
                response = function(messages, tools, model)
                report['model_responses'].append({'phase': phase, 'model': model, 'response': response})
                return response
            return call
        for _ in range(4):
            if not process_next(fixture.db, recording(backend, 'selection'), recording(reviewer, 'review')):
                break
        else:
            raise RuntimeError('Fila não esvaziou no limite esperado.')
        analyses = list_analyses(fixture.db)
        report['analysis_statuses'] = [{'status': a['status'], 'review': a.get('review', {}).get('status')}
                                       for a in analyses]
        checks['analyses_completed'] = all(a['status'] == 'completed' for a in analyses)
        checks['wide_reviews_completed'] = all(a.get('review', {}).get('status') == 'completed' for a in analyses)
        checks['analysis_did_not_change_state'] = load_state(fixture.db) == before
        proposals = [p for p in list_proposals(fixture.db) if p['status'] == 'pending'
                     and p['payload'].get('kind') != 'plan'
                     and p['payload']['after'].get('nextTargets') == [{'load_kg': 7, 'reps': 8}] * 2]
        checks['exact_target_available'] = len(proposals) == 1
        if not proposals:
            raise RuntimeError('Nenhuma proposta pendente corresponde à meta calculada 7 kg × 8/8.')
        proposal_id = proposals[0]['id']
        for scenario in ('approve_undo', 'reject', 'stale_plan', 'stale_profile', 'newer_workout'):
            clone = fixture.root / f'{scenario}.sqlite'
            with closing(connect(fixture.db)) as source, closing(sqlite3.connect(clone)) as destination:
                source.backup(destination)
            with http_server(clone) as request:
                state = request('/api/state')
                if scenario == 'approve_undo':
                    try:
                        request('/api/proposals/decision', {'id': proposal_id, 'decision': 'approve'}, authorized=False)
                        checks['unauthorized_approval_blocked'] = False
                    except HTTPError as exc:
                        checks['unauthorized_approval_blocked'] = exc.code == 403
                        exc.close()
                    checks['unauthorized_request_preserves_state'] = request('/api/state') == state
                    decision = {'id': proposal_id, 'decision': 'approve', 'after': {'sets': 999}}
                    request('/api/proposals/decision', decision)
                    applied = request('/api/state')
                    checks['approved_only_future_targets'] = (
                        applied['sessions'] == state['sessions']
                        and applied['routines'][0]['exercises'][0]['nextTargets'] == [{'load_kg': 7, 'reps': 8}] * 2
                        and applied['routines'][0]['exercises'][0]['sets'] == 2)
                    request('/api/proposals/decision', decision)
                    checks['double_approval_idempotent'] = request('/api/state') == applied
                    request('/api/proposals/decision', {'id': proposal_id, 'decision': 'undo'})
                    checks['undo_restores_state'] = request('/api/state') == state
                elif scenario == 'reject':
                    request('/api/proposals/decision', {'id': proposal_id, 'decision': 'reject'})
                    checks['rejection_preserves_state'] = request('/api/state') == state
                else:
                    if scenario == 'stale_plan':
                        edited = copy.deepcopy(state['routines'][0]); edited['exercises'][0]['restSeconds'] = 150
                        request('/api/state', {'action': 'updateRoutine', 'routine': edited})
                    elif scenario == 'stale_profile':
                        request('/api/profile', {'confirmed': True, 'profile': {'goal': 'Novo objetivo sintético'}})
                    else:
                        later = copy.deepcopy(second); later.update(id='third', date='2026-10-03')
                        request('/api/state', {'action': 'addSession', 'session': later})
                    expected = request('/api/state')
                    try:
                        request('/api/proposals/decision', {'id': proposal_id, 'decision': 'approve'})
                    except HTTPError as exc:
                        if exc.code != 400:
                            raise
                        exc.close()
                    proposal = next(p for p in request('/api/proposals')['proposals'] if p['id'] == proposal_id)
                    checks[f'{scenario}_blocked'] = proposal['status'] == 'stale' and request('/api/state') == expected
            rows = history_rows(clone)
            checks[f'{scenario}_existing_history_unchanged'] = all(
                rows[table][:len(original_rows[table])] == original_rows[table] for table in original_rows)
        report['passed'] = all(checks.values())
    except Exception as exc:
        report.update(passed=False, error=f'{type(exc).__name__}: {exc}')
    finally:
        fixture.doCleanups()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = run_workflow()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(json.dumps({k: v for k, v in report.items() if k != 'model_responses'}, ensure_ascii=False, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
