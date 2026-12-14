import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from fitness_agent.container import create_container_app

class TestContainer(unittest.TestCase):
    def test_separate_port_and_database_keep_host_checks_and_disable_worker(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'index.html').write_text('<html>Container fixture</html>')
            path = root/'preview.sqlite'
            app = create_container_app(env={'FITNESS_DB_PATH':str(path),'FITNESS_PUBLIC_PORT':'8767','FITNESS_START_WORKER':'0'},frontend_dir=root)
            self.assertFalse(path.exists())
            with TestClient(app,base_url='http://127.0.0.1:8767') as client:
                self.assertEqual(client.get('/api/health').status_code,200)
                self.assertEqual(client.get('/').text,'<html>Container fixture</html>')
                self.assertEqual(client.get('/api/state').json()['sessions'],[])
                self.assertIsNone(app.state.worker)
                self.assertEqual(client.get('/api/health',headers={'Host':'public.invalid'}).status_code,403)
                self.assertEqual(client.post('/api/command',json={}).status_code,403)
            self.assertTrue(path.exists())

    def test_invalid_configuration_fails_before_opening_a_database(self):
        for settings in ({'FITNESS_PUBLIC_PORT':'0'},{'FITNESS_PUBLIC_PORT':'not-a-port'},{'FITNESS_START_WORKER':'yes'},{'FITNESS_PRIVATE_HOST':'public.invalid'}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                create_container_app(env=settings)

    def test_environment_keeps_the_configured_personal_database_real_only(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)/'personal.sqlite'
            env = {**os.environ,'FITNESS_DB_PATH':str(target),'FITNESS_OLLAMA_URL':'http://host.docker.internal:11434/api/chat'}
            source = """from fitness_agent.storage import PERSONAL_DB,validate_origin
from fitness_agent.agent import OLLAMA_URL
import json
try:
 validate_origin(PERSONAL_DB,'simulated')
except ValueError:
 print(json.dumps({'database':str(PERSONAL_DB),'ollama':OLLAMA_URL,'rejected_simulated':True}))
else:
 raise AssertionError('Personal data must reject simulated origin')
"""
            result = subprocess.run([sys.executable,'-c',source],env=env,capture_output=True,text=True,check=True)
            data=json.loads(result.stdout)
            self.assertEqual(Path(data['database']),target.resolve())
            self.assertEqual(data['ollama'],env['FITNESS_OLLAMA_URL'])
            self.assertTrue(data['rejected_simulated'])
            self.assertFalse(target.exists())
