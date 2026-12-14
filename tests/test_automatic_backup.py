import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fitness_agent.automatic_backup import MAX_SNAPSHOTS, snapshot_database


class TestAutomaticBackup(unittest.TestCase):
    def test_keeps_latest_copy_and_thirty_recent_snapshots(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'fitness.db'
            with closing(sqlite3.connect(source)) as db:
                db.execute('CREATE TABLE records(value TEXT)')
                db.execute("INSERT INTO records VALUES ('preserved')")
                db.commit()
            with patch.dict(os.environ, {'FITNESS_BACKUP_DIR': str(root / 'backups')}):
                for _ in range(MAX_SNAPSHOTS + 1):
                    snapshot_database(source)
            backup = root / 'backups'
            self.assertTrue((backup / 'fitness-latest.db').exists())
            snapshots = [path for path in backup.glob('fitness-*.db') if path.name != 'fitness-latest.db']
            self.assertEqual(len(snapshots), MAX_SNAPSHOTS)
            with closing(sqlite3.connect(backup / 'fitness-latest.db')) as db:
                self.assertEqual(db.execute('SELECT value FROM records').fetchone()[0], 'preserved')

    def test_does_nothing_without_a_backup_directory(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            source = Path(directory) / 'fitness.db'
            sqlite3.connect(source).close()
            self.assertIsNone(snapshot_database(source))
