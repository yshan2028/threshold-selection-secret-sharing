"""Tests of the operating-characteristics and context-free baseline scripts.

The expected values are worked out by hand; only the standard library is used.
"""

import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import context_free_baseline as cf  # noqa: E402
import operating_characteristics as oc  # noqa: E402
import threshold_rule as tr  # noqa: E402


class BinomialTailKnownAnswers(unittest.TestCase):
    def test_ten_runs(self):
        # Pr(Bin(10, 0.7) >= 8) = 45(.7^8)(.3^2) + 10(.7^9)(.3) + .7^10
        #                      = 0.2334744 + 0.1210608 + 0.0282475 = 0.3827828
        self.assertAlmostEqual(oc.binom_tail(10, 0.7, 8), 0.3827827864, places=9)
        # Pr(Bin(10, 0.9) >= 8) = 0.1937102 + 0.3874205 + 0.3486784 = 0.9298092
        self.assertAlmostEqual(oc.binom_tail(10, 0.9, 8), 0.9298091736, places=9)

    def test_edges(self):
        self.assertEqual(oc.binom_tail(10, 0.5, 0), 1.0)
        self.assertEqual(oc.binom_tail(10, 0.5, 11), 0.0)


class SelectionDistributionKnownAnswers(unittest.TestCase):
    """m = 10 runs, plug-in rule with p_min = 0.8, so k* = 8.

    Candidates t = 2, 3, 4 with P_t = 0.99, 0.90, 0.70 and t_min = 2. The
    oracle is t = 3 (0.90 >= 0.8 > 0.70), so selecting t = 4 is unsafe:
    Pr(select >= 4) = Pr(Bin(10, 0.7) >= 8) = 0.3827828.
    Pr(select >= 3) = 0.9298092, Pr(select >= 2) = 0.9998862, hence
    Pr(t = 2) = 0.0700770, Pr(t = 3) = 0.5470264, Pr(reject) = 0.0001138.
    """

    def setUp(self):
        self.probs = {2: 0.99, 3: 0.90, 4: 0.70}
        bounds = [k / 10 for k in range(11)]
        self.k_star = oc.critical_count(bounds, 0.8)
        self.pmf, self.reject, self.at_least = oc.selection_distribution(
            self.probs, 2, self.k_star, m=10
        )

    def test_critical_count(self):
        self.assertEqual(self.k_star, 8)

    def test_distribution(self):
        self.assertAlmostEqual(self.pmf[2], 0.0700769773, places=9)
        self.assertAlmostEqual(self.pmf[3], 0.5470263872, places=9)
        self.assertAlmostEqual(self.pmf[4], 0.3827827864, places=9)
        self.assertAlmostEqual(self.reject, 0.0001138491, places=9)
        self.assertAlmostEqual(sum(self.pmf.values()) + self.reject, 1.0, places=12)

    def test_oracle_and_violation(self):
        self.assertEqual(oc.oracle_threshold(self.probs, 2, 0.8), 3)
        t0 = oc.first_unsafe(self.probs, 2, 0.8)
        self.assertEqual(t0, 4)
        self.assertAlmostEqual(self.at_least[t0], 0.3827827864, places=9)

    def test_raising_t_min_removes_candidates(self):
        pmf, reject, _ = oc.selection_distribution(self.probs, 3, self.k_star, m=10)
        self.assertEqual(sorted(pmf), [3, 4])
        self.assertAlmostEqual(reject, 1 - 0.9298091736, places=9)


class CriticalCountTests(unittest.TestCase):
    def test_wilson_critical_count_is_smallest_passing(self):
        for n in (5, 15):
            for p_min in (0.80, 0.90, 0.95):
                with self.subTest(n=n, p_min=p_min):
                    alpha = tr.FAMILY_ALPHA / (n - 1)
                    k = oc.critical_count(oc.lower_bounds("wilson_split", n), p_min)
                    self.assertGreaterEqual(tr.wilson_lower(k, 1000, alpha), p_min)
                    self.assertLess(tr.wilson_lower(k - 1, 1000, alpha), p_min)

    def test_integer_t_min_matches_policy(self):
        for n in range(2, 40):
            for context in tr.CONTEXT_ORDER:
                with self.subTest(n=n, context=context):
                    self.assertEqual(
                        oc.t_min_int(context, n), tr.threshold_minimum(context, n)
                    )


class ContextFreeTests(unittest.TestCase):
    def test_spread_policy(self):
        # lam = 1 is the paper's policy; lam = 0 gives the high group's policy.
        for n in tr.COMMITTEE_SIZES:
            for c in tr.CONTEXT_ORDER:
                with self.subTest(n=n, c=c):
                    self.assertEqual(
                        cf.spread_policy(c, n, Fraction(1)),
                        (tr.threshold_minimum(c, n), tr.CONTEXT_POLICY[c]["p_min"]),
                    )
                    self.assertEqual(
                        cf.spread_policy(c, n, Fraction(0)),
                        (oc.t_min_int("high", n), 0.95),
                    )
        # n = 5, lam = 3/2: low t_min = max(2, ceil(4 - 1.5 * (4 - 2))) = 2 and
        # p_min = 0.95 - 1.5 * 0.15 = 0.725.
        self.assertEqual(cf.spread_policy("low", 5, Fraction(3, 2)), (2, 0.725))

    def test_summary_worked_by_hand(self):
        # Two conditions, equal weights. In the first the high group is
        # rejected: rule coverage 2/3, CF-high 0. In the second, low 5, middle 5,
        # high 4: coverage 1 for both, dt = 1 for low and middle.
        weights = {"low": 1, "middle": 1, "high": 1}
        decisions = {
            (5, 60): {"low": 4, "middle": 4, "high": None},
            (5, 80): {"low": 5, "middle": 5, "high": 4},
        }
        row, _ = cf.summarise(decisions, weights, n_values=(5,), q_pcts=(60, 80))
        self.assertAlmostEqual(row["rule_coverage"], (2 / 3 + 1) / 2)
        self.assertAlmostEqual(row["cf_high_coverage"], 0.5)
        self.assertEqual(row["conditions_cf_feasible"], 1)
        self.assertEqual(row["cells_served_only_by_rule"], 2)
        self.assertEqual(row["mean_dt_low"], 1)
        self.assertEqual(row["conditions_dt_pos_middle"], 1)
        self.assertEqual(row["cells_dt_negative"], 0)

    def test_negative_gain_is_an_error(self):
        decisions = {(5, 80): {"low": 3, "middle": 4, "high": 4}}
        with self.assertRaises(RuntimeError):
            cf.summarise(decisions, {"low": 1, "middle": 1, "high": 1}, (5,), (80,))


if __name__ == "__main__":
    unittest.main()
