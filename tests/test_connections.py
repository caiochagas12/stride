"""Conexões devem fechar no sucesso e no erro, preservando transações."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fitness_agent.storage import initialize, import_json
from fitness_agent.tools import list_sessions


class TestConnections(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'test.sqlite'
        self.demo = Path(__file__).resolve().parents[1] / 'demo' / 'exemplo_SIMULADO.json'
        self.connections = []
        original_connect = sqlite3.connect

        def track(*args, **kwargs):
            connection = original_connect(*args, **kwargs)
            self.connections.append(connection)
            return connection

        patcher = patch('fitness_agent.storage.sqlite3.connect', side_effect=track)
        patcher.start()
        self.addCleanup(patcher.stop)

    def assert_connections_closed(self):
        self.assertTrue(self.connections)
        for connection in self.connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute('SELECT 1')

    def test_initialize_import_and_read_close_connections(self):
        initialize(self.db)
        self.assert_connections_closed()
        import_json(self.db, self.demo)
        self.assert_connections_closed()
        result = list_sessions(self.db, '2026-10-12', '2026-10-18', 'simulated')
        self.assertEqual(len(result['sessions']), 2)
        self.assert_connections_closed()

    def test_failed_read_closes_connection(self):

        with self.assertRaises(sqlite3.OperationalError):
            list_sessions(self.db, '2026-10-12', '2026-10-18')
        self.assert_connections_closed()

    def test_failed_import_rolls_back_and_closes_connection(self):
        initialize(self.db)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute('''CREATE TRIGGER reject_sets BEFORE INSERT ON work_sets
                          BEGIN SELECT RAISE(ABORT, 'test failure'); END''')

        with self.assertRaises(sqlite3.IntegrityError):
            import_json(self.db, self.demo)
        self.assert_connections_closed()
        with closing(sqlite3.connect(self.db)) as db:
            for table in ('sessions', 'exercises', 'work_sets'):
                self.assertEqual(db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0)
