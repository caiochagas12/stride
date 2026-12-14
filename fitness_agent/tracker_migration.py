"""Migração explícita do Stride antigo, com backup e histórico preservado."""
import argparse
import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from .storage import PERSONAL_DB
from .tracker_storage import (initialize_tracker, connect, archive, write_session,
                              validate_session, validate_routine, load_state, now)


def migrate(source, program, db_path=PERSONAL_DB, backup_dir=None):
    source, program = Path(source), Path(program)
    raw = source.read_bytes()
    old = json.loads(raw)
    routines = json.loads(program.read_text(encoding='utf8'))['routines']
    sessions = []
    for item in old.get('sessions', []):
        session = {'id': item['id'], 'date': item['date'], 'routine': item['name'],
                   'origin': 'real', 'routineId': item.get('routineId', ''),
                   'createdAt': item.get('createdAt'), 'notes': item.get('notes', ''),
                   'exercises': [
                       {'exerciseId': e['exerciseId'], 'name': e['name'], 'muscle': e.get('muscle', 'Other'),
                        'load_convention': e.get('load') or 'Não informada',
                        'sets': [{'load_kg': s['weight'], 'reps': s['reps'], 'rir': s.get('rir')}
                                 for s in e['sets']]} for e in item['exercises']]}
        validate_session(session)
        sessions.append(session)
    for routine in routines:
        validate_routine(routine)
    if len(routines) != 4 or len({r['id'] for r in routines}) != 4:
        raise ValueError('Esperadas quatro fichas distintas no programa ABCD.')
    backup = Path(backup_dir) if backup_dir else Path(db_path).parent / 'backups' / ('unificacao-' + now().replace(':','-'))
    backup.mkdir(parents=True, exist_ok=False)
    shutil.copy2(source, backup / 'stride-original.json')
    shutil.copy2(program, backup / 'novo-abcd.json')
    if Path(db_path).exists():
        with closing(sqlite3.connect(db_path)) as current, closing(sqlite3.connect(backup/'fitness.db')) as saved:
            current.backup(saved)
    initialize_tracker(db_path)
    digest = hashlib.sha256(raw + program.read_bytes()).hexdigest()
    with closing(connect(db_path)) as db, db:
        applied = db.execute("SELECT 1 FROM tracker_archive WHERE kind='migration' AND source_key=?", (digest,)).fetchone()
        if not applied:
            archive(db, 'legacy_state', str(source), old)
            for row in db.execute('SELECT id,payload FROM routines').fetchall():
                archive(db, 'routine_replaced', row['id'], json.loads(row['payload']))
            for routine in old.get('routines', []):
                archive(db, 'legacy_routine', routine['id'], routine)
            for session in sessions:
                write_session(db, session)

            db.execute('DELETE FROM routines')
            for routine in routines:
                db.execute('INSERT INTO routines VALUES (?,?)', (routine['id'],json.dumps(routine,ensure_ascii=False)))
            archive(db, 'migration', digest, {'source':str(source), 'program':str(program)})
    state = load_state(db_path)
    for expected in sessions:
        saved = next(s for s in state['sessions'] if s['id'] == expected['id'])
        for key in ('date', 'routine', 'notes', 'exercises', 'routineId'):
            if saved[key] != expected[key]:
                raise RuntimeError(f'Conferência da migração falhou: {expected["id"]}, {key}')
    return {'backup': str(backup), 'migrated_sessions': len(sessions),
            'total_sessions': len(state['sessions']), 'active_routines': len(state['routines']),
            'already_applied': bool(applied)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('--program', default=str(Path(__file__).resolve().parents[1]/'registros/abcd-notion.json'))
    args = parser.parse_args()
    print(json.dumps(migrate(args.source, args.program), ensure_ascii=False, indent=2))
