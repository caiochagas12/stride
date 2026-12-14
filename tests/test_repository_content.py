"""Publication guards check source paths and content without exposing secrets."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('repository_content',
    Path(__file__).resolve().parents[1] / 'scripts/check_repository_content.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


class TestRepositoryContent(unittest.TestCase):
    def test_private_and_generated_files_are_rejected(self):
        for path in ('fitness.db', 'tests/fixture.sqlite-wal', 'backups/copy.json',
                     'registros/profile.json', '.env', 'frontend/.env.production',
                     'frontend/dist/index.html', 'frontend/node_modules/x.js',
                     'docs/README_LOCAL.md', 'frontend/private-screen.png', 'remote-access.json'):
            with self.subTest(path=path):
                self.assertTrue(check.violations(path, b'example'))

    def test_source_synthetic_fixtures_and_public_assets_are_allowed(self):
        for path, data in [('README.md', b'Project guide'), ('Dockerfile', b'FROM python:3.15-slim'),
                           ('compose.yaml', b'services: {}'), ('.dockerignore', b'**'), ('tests/fixtures/program.json', b'{}'),
                           ('docs/public/ARCHITECTURE.md', b'Architecture'),
                           ('frontend/public/stride-192.png', b'\x89PNG\x00'),
                           ('frontend/public/fonts/Inter.ttf', b'\x00\xff'),
                           ('.agents/skills/verify-fitness-agent/scripts/control.py', b'pass')]:
            with self.subTest(path=path):
                self.assertEqual(check.violations(path, data), [])

    def test_credential_patterns_are_reported_without_their_values(self):
        examples = ['ghp' + '_' + 'a' * 36, 'github' + '_pat_' + 'b' * 35,
                    '-----BEGIN ' + 'RSA PRIVATE KEY-----']
        for value in examples:
            result = check.violations('scripts/example.py', ('first\n' + value).encode())
            self.assertTrue(result)
            self.assertIn(':2:', result[0])
            self.assertNotIn(value, '\n'.join(result))

    def test_machine_paths_and_configured_hostname_are_rejected(self):
        path = 'C:' + '/Users/' + 'example/project'
        self.assertTrue(check.violations('README.md', path.encode()))
        host = 'machine.' + 'private.example'
        result = check.violations('README.md', host.encode(), [host])
        self.assertTrue(result)
        self.assertNotIn(host, '\n'.join(result))
        self.assertEqual(check.violations('README.md', b'ABSOLUTE_PROJECT_PATH and Path.home()'), [])


if __name__ == '__main__':
    unittest.main()
