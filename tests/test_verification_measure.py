"""O medidor não trata respostas inválidas ou falhas rápidas como sucesso."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from test_verification_control import control

SCRIPT = Path(__file__).resolve().parents[1] / '.agents/skills/verify-fitness-agent/scripts/measure.py'
spec = importlib.util.spec_from_file_location('verification_measure', SCRIPT)
measure = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {'control': control}):
    spec.loader.exec_module(measure)

class TestVerificationMeasure(unittest.TestCase):
    def test_failed_fast_response_is_not_successful_latency(self):
        summary = measure.summarize([{'ok': False, 'elapsed_ms': 1},
                                     {'ok': True, 'elapsed_ms': 20},
                                     {'ok': True, 'elapsed_ms': 30}], max_ms=25)
        self.assertEqual(summary['errors'], 1)
        self.assertEqual(summary['median_ms'], 25)
        self.assertEqual(summary['min_ms'], 20)
        self.assertEqual(summary['over_budget'], 1)

    def test_wrong_success_body_is_rejected(self):
        for endpoint in measure.ENDPOINTS:
            self.assertFalse(measure.valid_payload(endpoint, {'error': 'wrong body'}))
        self.assertFalse(measure.valid_payload('/api/state', {'sessions': []}))
        self.assertTrue(measure.valid_payload('/api/state', {'sessions': [], 'routines': []}))

    def test_failures_keep_report_and_reject_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'evidence').mkdir()
            with patch.object(control, 'doctor', return_value={'sessions': 0, 'routines': 0}), \
                 patch.object(control, 'manifest', return_value={'url': 'http://127.0.0.1:1', 'identity': 'test'}), \
                 patch.object(measure, 'urlopen', side_effect=TimeoutError), \
                 self.assertRaises(RuntimeError):
                measure.measure(root, count=1)
            result = json.loads((root / 'evidence/http-timing.json').read_text(encoding='utf-8'))
            self.assertFalse(result['passed'])
            self.assertTrue(all(s['errors'] == 1 for s in result['summary'].values()))
            self.assertTrue(all(s['median_ms'] is None for s in result['summary'].values()))

    def test_invalid_limits_rejected_before_connecting(self):
        for limit in (0, -1, float('nan'), float('inf')):
            with self.assertRaises(ValueError):
                measure.measure(Path('.'), max_ms=limit)
        with self.assertRaises(ValueError):
            measure.measure(Path('.'), count=51)
