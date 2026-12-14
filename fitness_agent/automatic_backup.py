"""Cópia local independente após registrar um treino."""
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from shutil import copy2


MAX_SNAPSHOTS = 30


def snapshot_database(db_path):
    directory = os.environ.get('FITNESS_BACKUP_DIR')
    if not directory:
        return None
    source = Path(db_path).resolve()
    target = Path(directory).resolve() / 'fitness-latest.db'
    if source == target:
        raise ValueError('O backup automático precisa usar outra pasta.')
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix('.tmp')
    try:
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as original, closing(sqlite3.connect(temporary)) as copy:
            original.backup(copy)
            if copy.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise RuntimeError('A cópia automática do banco não passou na verificação.')
            copy.commit()
        os.replace(temporary, target)
        timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        copy2(target, target.parent / f'fitness-{timestamp}.db')
        snapshots = sorted((path for path in target.parent.glob('fitness-*.db') if path != target), reverse=True)
        for outdated in snapshots[MAX_SNAPSHOTS:]:
            outdated.unlink()
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return target
