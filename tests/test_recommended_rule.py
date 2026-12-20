"""The recommended setting (scripts/recommended_rule.py) against the stored results."""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import recommended_rule as rr  # noqa: E402
import threshold_rule as tr  # noqa: E402


class CriticalCounts(unittest.TestCase):
    def test_pilot_cutoffs(self):
        # Section 4.5: unsplit exact cut-offs at m = 128 are 111, 122 and 126.
        self.assertEqual([rr.critical_count(128, p) for p in (0.80, 0.90, 0.95)], [111, 122, 126])


class StoredDecisions(unittest.TestCase):
    def test_primary_seed_matches_recommended_results(self):
        stored = json.loads((ROOT / "supplementary/revision1/recommended_results.json").read_text())
        expected = stored["thresholds"]["recommended"]
        for n in tr.COMMITTEE_SIZES:
            for q in (60, 80, 95):
                counts = tr.calibration_counts(n, q / 100, tr.BASE_SEED)
                for g in tr.CONTEXT_ORDER:
                    got = rr.select_threshold(g, n, counts)["threshold"]
                    self.assertEqual(got, expected[f"{n}|{q}|{g}"], (n, q, g))


if __name__ == "__main__":
    unittest.main()
