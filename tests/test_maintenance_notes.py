import copy
import tempfile
import unittest
from pathlib import Path
from ppl_ul_scenarios import prepare
from fitness_agent.review_presentation import maintenance_notes

class TestMaintenanceNotes(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.payload = next(j['evidence'] for j in prepare(Path(self.temp.name)/'test.sqlite', 'stagnant') if j['routine'] == 'A — Push')

    def test_maintain_explains_recorded_reps_and_does_not_mutate_snapshot(self):
        before = copy.deepcopy(self.payload)
        notes = maintenance_notes(self.payload)
        note = next(n for n in notes if n['exercise'] == 'Plate-Loaded Bench Press')
        self.assertEqual(note['status'], 'maintain')
        self.assertIn('Recorded reps: 8, 8, 8', note['text'])
        self.assertIn('not all', note['text'].lower())
        self.assertEqual(note['source'], 'program_recorded_facts')
        self.assertEqual(self.payload, before)

    def test_missing_rir_does_not_claim_maintain_is_supported(self):
        self.payload['session']['exercises'][0]['sets'][0]['rir'] = None
        note = maintenance_notes(self.payload)[0]
        self.assertEqual(note['status'], 'insufficient_data')
        self.assertIn('RIR is missing', note['text'])

    def test_zero_rir_is_known_even_when_outside_prescribed_range(self):
        for entry in self.payload['session']['exercises'][0]['sets']:
            entry['rir'] = 0
        note = maintenance_notes(self.payload)[0]
        self.assertEqual(note['status'], 'insufficient_data')
        self.assertNotIn('RIR is missing', note['text'])

    def test_incompatible_history_is_not_treated_as_stable_progress(self):
        self.payload['proposals'] = []
        self.payload['session']['exercises'][0]['sets'][0]['load_kg'] += 1
        self.assertEqual(maintenance_notes(self.payload)[0]['status'], 'insufficient_data')
