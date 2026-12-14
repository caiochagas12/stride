import copy
import json
import tempfile
import unittest
from pathlib import Path

from fitness_agent.agent import check_prompt_budget
from fitness_agent.coach_review import context
from fitness_agent.model_context import review_context
from ppl_ul_scenarios import prepare


class TestModelContext(unittest.TestCase):
    def test_compaction_preserves_every_exposure_set_and_unknown_rir(self):
        with tempfile.TemporaryDirectory() as directory:
            payload = prepare(Path(directory) / 'ppl.sqlite', 'missing_rir')[0]['evidence']
            original = context(payload)
            before = copy.deepcopy(original)
            compact = review_context(original)
            projection = compact['facts']['history.progression']
            for raw, wire in zip(original['facts']['history.progression'], projection['items']):
                self.assertEqual(raw['exercise'], wire['exercise'])
                for old_group, new_group in zip(raw['groups'], wire['groups']):
                    self.assertEqual(len(old_group['exposures']), len(new_group['exposures']))
                    for old, new in zip(old_group['exposures'], new_group['exposures']):
                        self.assertEqual(new[:3], [old['date'], old['routine'], old['position']])
                        self.assertEqual(new[3], [[s['load_kg'], s['reps'], s['rir']] for s in old['sets']])
                    self.assertEqual(new_group['comparisons'], [[c[k] for k in projection['comparison_columns']] for c in old_group['comparisons']])
            self.assertEqual(original, before)
            self.assertEqual(compact['facts']['history.weeks'], original['facts']['history.weeks'])
            self.assertEqual(compact['plan'], original['plan'])
            self.assertLess(len(json.dumps(compact)), len(json.dumps(original)))

    def test_observed_truncation_signatures_are_rejected_without_rejecting_larger_valid_prompts(self):
        for limit, count in [(8192, 4098), (16384, 8194), (16384, 16384)]:
            with self.subTest(limit=limit, count=count), self.assertRaises(ValueError):
                check_prompt_budget({'prompt_eval_count': count}, limit)
        check_prompt_budget({'prompt_eval_count': 12457}, 16384)
        check_prompt_budget({'prompt_eval_count': 6000}, 8192)
