"""Host privado opt-in, sem relaxar token nem bind local da API."""
import unittest

from fastapi.testclient import TestClient
import test_tracker
from fitness_agent.api import create_app, validate_private_host


class TestPrivateAccess(unittest.TestCase):
    setUp = test_tracker.TestTracker.setUp
    host = 'fitness-pc.example-tailnet.ts.net'

    def test_default_still_rejects_tailscale_host(self):
        with TestClient(create_app(self.db, start_worker=False, port=8767), base_url='http://127.0.0.1:8767') as client:
            self.assertEqual(client.get('/api/state', headers={'Host': self.host}).status_code, 403)

    def test_explicit_host_accepts_reads_and_still_requires_token_for_writes(self):
        app = create_app(self.db, start_worker=False, port=8767, private_host=self.host)
        with TestClient(app, base_url='https://' + self.host) as client:
            self.assertEqual(client.get('/api/state').status_code, 200)
            command = {'action': 'addSession', 'session': test_tracker.session()}
            self.assertEqual(client.post('/api/state', json=command).status_code, 403)
            token = client.get('/api/token').json()['token']
            response = client.post('/api/state', json=command, headers={'X-Log-Token': token})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.json()['sessions']), 1)
            self.assertEqual(client.get('/api/state', headers={'Host': self.host + ':443'}).status_code, 200)
            self.assertEqual(client.get('/api/state', headers={'Host': self.host + ':8767'}).status_code, 200)
            self.assertEqual(client.get('/api/state', headers={'Host': '127.0.0.1:8767'}).status_code, 200)

    def test_neighbour_host_and_other_ports_are_not_trusted(self):
        app = create_app(self.db, start_worker=False, port=8767, private_host=self.host)
        with TestClient(app, base_url='https://' + self.host) as client:
            for host in ('other.example-tailnet.ts.net', self.host + '.evil.example', self.host + ':8768', 'evil.example'):
                with self.subTest(host=host):
                    self.assertEqual(client.get('/api/state', headers={'Host': host}).status_code, 403)

    def test_malformed_configuration_fails_before_startup(self):
        for host in ('*', '*.ts.net', 'https://' + self.host, self.host + '/path', 'tailscale.com',
                     'pc..tailnet.ts.net', 'pc.ts.net', self.host + ':443', self.host + '\n', 42):
            with self.subTest(host=host), self.assertRaises(ValueError):
                validate_private_host(host)
        self.assertEqual(validate_private_host(self.host), self.host)
        self.assertIsNone(validate_private_host(None))
