import importlib.util
import sqlite3
import tempfile
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).parents[1] / 'scripts' / 'sqlite_backup.py'
SPEC = importlib.util.spec_from_file_location('sqlite_backup', MODULE_PATH)
sqlite_backup = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sqlite_backup)


class TestSqliteBackup(unittest.TestCase):
    def test_copy_creates_a_checked_replacement_file(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source.db'
            destination = Path(directory) / 'nested' / 'destination.db'
            db = sqlite3.connect(source)
            try:
                db.execute('create table records(value text)')
                db.execute("insert into records values ('preserved')")
                db.commit()
            finally:
                db.close()
            sqlite_backup.copy_database(source, destination)
            db = sqlite3.connect(destination)
            try:
                self.assertEqual(db.execute('select value from records').fetchone()[0], 'preserved')
                self.assertEqual(db.execute('pragma integrity_check').fetchone()[0], 'ok')
            finally:
                db.close()

    def test_copy_rejects_the_same_file(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / 'fitness.db'
            sqlite3.connect(database).close()
            with self.assertRaises(ValueError):
                sqlite_backup.copy_database(database, database)
