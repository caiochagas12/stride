"""Controlled model responses for the disposable browser E2E, never production."""
import argparse
import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location('verification_control', ROOT / '.agents/skills/verify-fitness-agent/scripts/control.py')
control = importlib.util.module_from_spec(spec)
spec.loader.exec_module(control)


def run_fixture(run, action):
    from fitness_agent.analysis import list_analyses, process_next
    from fitness_agent.coach_review import DOMAINS
    from fitness_agent.planning import list_proposals
    from fitness_agent.profile import save_profile
    from fitness_agent.tracker_storage import execute_command, load_state

    run = control.run_dir(run)
    control.doctor(run)
    db = Path(control.manifest(run)['db'])
    now = datetime.now(timezone.utc)
    if action == 'outage':
        def unavailable(*args):
            raise URLError('SIMULATED Ollama unavailable')
        assert process_next(db, backend=unavailable, now=now)
        item = list_analyses(db)[0]
        assert item['status'] == 'queued' and item['recovery']['next_attempt_at']
    elif action == 'recover':
        calls = 0
        def review(*args):
            nonlocal calls
            calls += 1
            if calls == 1:
                return {'content': '{}'}
            return {'content': json.dumps({'decision': 'maintain', 'assessment': {key: 'maintain' for key in DOMAINS},
                'hypothesis': 'Manter o planejamento e acompanhar as próximas execuções.',
                'uncertainties': ['Recuperação e execução não foram medidas.'], 'evidence_ids': ['session.effort'],
                'reference_ids': [], 'changes': [], 'schedule': None})}
        assert process_next(db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
                            reviewer=review, structured_review=False, now=now + timedelta(minutes=2))
        item = list_analyses(db)[0]
        assert item['status'] == 'completed' and not item.get('recovery')
        stages = {event['stage'] for event in item['events']}
        assert {'selection_verified', 'review_rejected', 'review_verified'} <= stages
        assert calls == 2
    elif action == 'proposal':
        save_profile(db, {'goal': 'Synthetic E2E approval fixture'}, confirmed=True)
        routine = {'id': 'e2e-approval-routine', 'name': 'E2E approval fixture', 'exercises': [{
            'exerciseId': 'custom-e2e', 'name': 'Preacher Curl', 'muscle': 'Biceps',
            'load_convention': 'Weight per dumbbell', 'sets': 2, 'minReps': 8, 'maxReps': 12,
            'targetRirMin': 1, 'targetRirMax': 2, 'restSeconds': 120}]}
        execute_command(db, {'action': 'addRoutine', 'routine': routine})
        session = {'id': 'e2e-approval-session', 'routineId': routine['id'], 'routine': routine['name'],
            'date': json.loads((Path(run) / 'fixture.json').read_text(encoding='utf-8'))['date'],
            'origin': 'real', 'notes': 'SYNTHETIC approval setup only.',
            'exercises': [{**{k: routine['exercises'][0][k] for k in ('exerciseId', 'name', 'muscle', 'load_convention')},
                          'sets': [{'load_kg': 6.5, 'reps': 10, 'rir': 1}, {'load_kg': 6.5, 'reps': 8, 'rir': 1}]}]}
        execute_command(db, {'action': 'addSession', 'session': session})
        response = {'decision': 'propose', 'assessment': {key: 'maintain' for key in DOMAINS},
            'hypothesis': 'Experimentar RIR um pouco maior e avaliar as próximas execuções, sem presumir fadiga.',
            'uncertainties': ['Recuperação e execução atuais não foram medidas.'],
            'evidence_ids': ['session.effort', 'profile.goal'], 'reference_ids': ['acsm2026'],
            'changes': [{'action': 'edit_exercise', 'routine_id': routine['id'],
                         'exercise_id': 'custom-e2e', 'values': {'targetRirMin': 2, 'targetRirMax': 3}}],
            'schedule': None}
        response['assessment']['rir'] = 'propose'
        assert process_next(db, backend=lambda *args: {'content': '{"suggestion_id":"maintain"}'},
            reviewer=lambda *args: {'content': json.dumps(response)}, structured_review=False)
        proposals = list_proposals(db)
        analyses = list_analyses(db)
        assert len(proposals) == 1 and proposals[0]['status'] == 'pending', analyses[0].get('review')
        assert load_state(db)['routines'][0]['exercises'][0].get('nextTargets') is None
    elif action == 'recording':
        execute_command(db, {'action': 'addRoutine', 'routine': {
            'id': 'e2e-recording', 'name': 'Recording fixture', 'exercises': [
                {'exerciseId': 'custom-recording-' + str(i), 'name': name, 'muscle': 'Other',
                 'load_convention': 'Weight per dumbbell', 'sets': 3, 'minReps': 8, 'maxReps': 12,
                 'restSeconds': 90} for i, name in enumerate(['Recording curl', 'Recording press'])]}})
    elif action == 'verify-recording':
        from contextlib import closing
        import sqlite3
        with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            session = connection.execute("SELECT id FROM sessions WHERE routine='Recording fixture'").fetchall()
            assert len(session) == 1
            sid = session[0]['id']
            routine = json.loads(connection.execute(
                "SELECT payload FROM routines WHERE id='e2e-recording'").fetchone()['payload'])
            routine_groups = [exercise.get('superset_group') for exercise in routine['exercises']]
            assert len(routine_groups) == 2 and routine_groups[0] and routine_groups[0] == routine_groups[1]
            rows = connection.execute('''SELECT w.set_type,e.superset_group FROM work_sets w
                JOIN exercises e ON e.id=w.exercise_id WHERE e.session_id=? ORDER BY e.position,w.position''', (sid,)).fetchall()
            assert [(r['set_type'], r['superset_group']) for r in rows] == [
                ('working', routine_groups[0])] * 6
            signals = connection.execute('SELECT warmup_done,preparation_done FROM exercises WHERE session_id=? ORDER BY position', (sid,)).fetchall()
            assert [tuple(row) for row in signals] == [(1, 0), (None, 1)]
            cardio = connection.execute('SELECT duration_seconds,speed_kmh,incline_percent FROM session_cardio WHERE session_id=?', (sid,)).fetchone()
            assert tuple(cardio) == (780, 4.5, 13)
        control.write_json(run / 'evidence' / 'e2e-recording-sqlite.json', {'passed': True,
            'sessions': 1, 'set_types': [r['set_type'] for r in rows], 'cardio': list(cardio)})
    elif action == 'verify-approval':
        from contextlib import closing
        import sqlite3
        with closing(sqlite3.connect(db.as_uri() + '?mode=ro', uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            row = connection.execute('SELECT status,payload FROM training_proposals').fetchone()
            assert row['status'] == 'approved'
            after = json.loads(row['payload'])['after']
            expected = next(exercise for routine in after['routines'] if routine['id'] == 'e2e-approval-routine'
                            for exercise in routine['exercises'] if exercise['exerciseId'] == 'custom-e2e')
            actual = json.loads(connection.execute('SELECT payload FROM routines WHERE id=?',
                ('e2e-approval-routine',)).fetchone()['payload'])['exercises'][0]
            assert (actual['targetRirMin'], actual['targetRirMax']) == (expected['targetRirMin'], expected['targetRirMax'])
            assert connection.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 2
        control.write_json(run / 'evidence' / 'e2e-approval-sqlite.json', {'status': 'approved',
            'target_rir': [actual['targetRirMin'], actual['targetRirMax']], 'session_count': 2, 'simulated_model': True})
    else:
        raise ValueError('Unknown fixture action')
    result = {'action': action, 'simulated_model': True, 'analyses': list_analyses(db), 'proposals': list_proposals(db)}
    control.write_json(run / 'evidence' / f'e2e-{action}.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('action', choices=('outage', 'recover', 'proposal', 'verify-approval', 'recording', 'verify-recording'))
    args = parser.parse_args()
    result = run_fixture(args.run, args.action)
    print(json.dumps({'action': result['action'], 'passed': True, 'simulated_model': True}))
