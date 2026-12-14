"""The Python HTTP result must be consumable by the actual frontend parser."""
import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from fitness_agent.api import create_app
from fitness_agent.tracker_contract import CommandInput, LIMITS

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('contract_generator', ROOT / 'scripts/generate_tracker_contract.py')
generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)


class TrackerContractTests(unittest.TestCase):
    def test_generated_file_is_current_and_drift_is_detected(self):
        expected = generator.generate()
        self.assertEqual(generator.OUTPUT.read_text(encoding='utf8'), expected)
        with tempfile.TemporaryDirectory() as folder:
            stale = Path(folder) / 'stale.ts'
            stale.write_text(expected + '\n// drift', encoding='utf8')
            with patch.object(generator, 'OUTPUT', stale), patch('sys.argv', ['generator', '--check']):
                with self.assertRaises(SystemExit) as failure:
                    generator.main()
                self.assertEqual(failure.exception.code, 1)
        with self.assertRaisesRegex(ValueError, 'Runtime parser needs support'):
            generator.check_supported({'type': 'string', 'maxLength': 80})

    def test_absent_fields_are_not_materialized_and_reps_are_js_safe(self):
        command = self.session_command()
        parsed = TypeAdapter(CommandInput).validate_python(command)
        self.assertEqual(parsed.model_dump(exclude_unset=True), command)
        command['session']['exercises'][0]['sets'][0]['reps'] = LIMITS['safeInteger'] + 1
        with self.assertRaises(ValidationError):
            TypeAdapter(CommandInput).validate_python(command)

    @staticmethod
    def session_command():
        return {'action': 'addSession', 'session': {'id': 'x' * 120, 'routineId': 'opaque-routine',
            'routine': '🙂' * 40, 'date': '2026-10-01', 'origin': 'real', 'notes': '',
            'exercises': [{'exerciseId': 'opaque-imported-exercise', 'name': 'Preacher Curl',
                'load_convention': 'Weight per dumbbell', 'muscle': 'Biceps',
                'sets': [{'load_kg': 6.5, 'reps': 10, 'rir': 0}, {'load_kg': 7, 'reps': 8, 'rir': None}]}]}}

    def test_http_state_roundtrips_through_frontend_parser_and_cache(self):
        node = shutil.which('node')
        bundled = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node.exe'
        node = node or (str(bundled) if bundled.is_file() else None)
        if not node:
            self.fail('Node is required for the cross-language contract verification.')
        compile_result = subprocess.run([node, 'node_modules/typescript/bin/tsc', '-p', 'tsconfig.tests.json'],
            cwd=ROOT / 'frontend', capture_output=True, text=True, timeout=60)
        self.assertEqual(compile_result.returncode, 0, compile_result.stdout + compile_result.stderr)
        (ROOT / 'frontend/.training-tests/package.json').write_text('{"type":"commonjs"}', encoding='utf8')
        with tempfile.TemporaryDirectory() as folder:
            with TestClient(create_app(Path(folder) / 'test.sqlite', start_worker=False, port=8767),
                            base_url='http://127.0.0.1:8767') as client:
                token = {'X-Log-Token': client.get('/api/token').json()['token']}
                session = self.session_command()
                exercise = session['session']['exercises'][0]
                routine = {'id': 'opaque-routine', 'name': session['session']['routine'],
                    'exercises': [{k: exercise[k] for k in ('exerciseId', 'name', 'muscle', 'load_convention')} | {
                        'sets': 2, 'minReps': 8, 'maxReps': 12}]}
                response = client.post('/api/state', headers=token, json={'action': 'addRoutine', 'routine': routine})
                self.assertEqual(response.status_code, 200, response.text)
                response = client.post('/api/state', headers=token, json=session)
                self.assertEqual(response.status_code, 200, response.text)
                approved = copy.deepcopy(routine)
                approved['id'] = 'opaque-routine-approved'
                approved['exercises'][0]['nextTargets'] = [{'load_kg': 7, 'reps': 8}, {'load_kg': 7, 'reps': 8}]
                response = client.post('/api/state', headers=token, json={'action': 'addRoutine', 'routine': approved})
                self.assertEqual(response.status_code, 200, response.text)
                state = response.json()
                self.assertNotIn('targetRirMin', state['routines'][0]['exercises'][0])
                self.assertEqual(state['routines'][0]['exercises'][0]['loadReference']['loads'], [6.5, 7])
                code = '''
const assert = require('node:assert/strict');
const path = require('node:path');
const base = path.join(process.cwd(), '.training-tests/src/lib/training');
const {parseTrainingState} = require(path.join(base, 'state-contract.js'));
const {saveTrainingCache, readTrainingCache} = require(path.join(base, 'offline-workouts.js'));
const state = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
assert.deepEqual(parseTrainingState(state), state);
let raw;
const storage = {setItem(k,v) {raw=v}, getItem() {return raw}};
saveTrainingCache(storage,state);
assert.deepEqual(readTrainingCache(storage),state);
assert.equal(state.sessions[0].id.length,120);
assert.deepEqual(state.sessions[0].exercises[0].sets.map(s=>s.rir),[0,null]);
const invalid=structuredClone(state); invalid.sessions[0].exercises[0].sets[0].reps='10';
assert.throws(()=>saveTrainingCache(storage,invalid));
assert.deepEqual(readTrainingCache(storage),state);
console.log('HTTP -> generated parser -> offline cache passed.');
'''
                result = subprocess.run([node, '-e', code], cwd=ROOT / 'frontend', input=json.dumps(state),
                    capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                invalid = copy.deepcopy(session)
                invalid['session']['exercises'][0]['sets'][0]['reps'] = LIMITS['safeInteger'] + 1
                self.assertEqual(client.post('/api/state', headers=token, json=invalid).status_code, 400)


if __name__ == '__main__':
    unittest.main()
