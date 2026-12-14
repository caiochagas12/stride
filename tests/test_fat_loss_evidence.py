import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from scripts.build_fat_loss_evidence import CLAIMS, PAPERS, check, rebuild


class TestFatLossEvidence(unittest.TestCase):
    def test_rebuild_keeps_sources_claims_and_steroid_exclusion(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / 'evidence.sqlite'
            rebuild(database)
            check(database)
            with closing(sqlite3.connect(database)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM papers').fetchone()[0], len(PAPERS))
                self.assertEqual(db.execute('SELECT COUNT(*) FROM claims').fetchone()[0], len(CLAIMS))
                self.assertEqual(db.execute('SELECT COUNT(*) FROM claim_sources').fetchone()[0], sum(len(claim['sources']) for claim in CLAIMS))
                self.assertEqual(db.execute('SELECT COUNT(*) FROM papers WHERE excludes_anabolic_steroid_interventions = 0').fetchone()[0], 0)

