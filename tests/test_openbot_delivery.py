import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fitness_agent.api_service import ApiService
from fitness_agent.storage import connect
from fitness_agent.tracker_storage import initialize_tracker


def session():
    return {
        'id': 'session-e', 'routineId': 'routine-e', 'routine': 'E — Lower',
        'date': '2026-11-30', 'origin': 'real', 'notes': '',
        'exercises': [{
            'exerciseId': 'leg-curl', 'name': 'Leg Curl', 'muscle': 'Legs',
            'load_convention': 'Displayed machine load',
            'sets': [{'load_kg': 20, 'reps': 10, 'rir': 2}],
        }],
    }


class TestOpenBotDelivery(unittest.TestCase):
    def test_failed_delivery_survives_restart_and_is_not_repeated_after_success(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'stride.sqlite'
            initialize_tracker(db)
            service = ApiService(db)
            service.initialize()

            with patch('fitness_agent.jhony_review.closed_cycle_id', return_value=42):
                service.command({'action': 'addSession', 'session': session()},
                                cycle_notifier=lambda _: (_ for _ in ()).throw(OSError('OpenBot offline')))

            with closing(connect(db)) as connection:
                row = connection.execute('SELECT cycle_id,status,attempts,last_error FROM openbot_deliveries').fetchone()
                self.assertEqual(tuple(row), ('42', 'pending', 1, 'OpenBot offline'))

            delivered = []
            restarted = ApiService(db)
            restarted.initialize(cycle_notifier=lambda cycle_id: delivered.append(cycle_id))
            restarted.initialize(cycle_notifier=lambda cycle_id: delivered.append(cycle_id))

            self.assertEqual(delivered, ['42'])
            with closing(connect(db)) as connection:
                row = connection.execute('SELECT status,attempts,last_error FROM openbot_deliveries').fetchone()
                self.assertEqual(tuple(row), ('sent', 2, None))


if __name__ == '__main__':
    unittest.main()
