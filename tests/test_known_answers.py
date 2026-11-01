"""Known-answer tests.

Each expected value was worked out by hand and checked with an independent
library (statsmodels proportion_confint with method="wilson", SciPy binom.sf
and the published examples of Newcombe 1998). The code under test is not used
to make any expected value.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import exact_check  # noqa: E402
import threshold_rule as tr  # noqa: E402


class WilsonKnownAnswers(unittest.TestCase):
    def test_eight_of_ten_at_one_sided_five_percent(self):
        # p = 0.8, m = 10, z = 1.6449: (0.93528 - 0.24818) / 1.27055 = 0.54079
        self.assertAlmostEqual(tr.wilson_lower(8, 10, 0.05), 0.5407928, places=6)

    def test_bonferroni_bound_used_by_the_rule(self):
        # n = 5 gives four candidates, so alpha = 0.05 / 4 = 0.0125 per candidate.
        self.assertAlmostEqual(tr.wilson_lower(900, 1000, 0.0125), 0.8766959, places=6)
        # All successes: the bound is m / (m + z^2) = 1000 / 1005.024 = 0.99500.
        self.assertAlmostEqual(tr.wilson_lower(1000, 1000, 0.0125), 0.9950012, places=6)

    def test_no_successes_gives_zero(self):
        self.assertEqual(tr.wilson_lower(0, 1000, 0.0125), 0.0)

    def test_two_sided_interval(self):
        # 974 of 1,000 (Table 2, n = 5, q = 60%, low group); statsmodels gives
        # (0.962176, 0.982196).
        lo, hi = tr.wilson_interval(974, 1000)
        self.assertAlmostEqual(lo, 0.962176, places=6)
        self.assertAlmostEqual(hi, 0.982196, places=6)


class NewcombeKnownAnswers(unittest.TestCase):
    def test_published_example(self):
        # Newcombe (1998), Table III, example (e): 36, 12, 2, 0 -> [0.0569, 0.3404].
        lo, hi = tr.newcombe_paired(36, 12, 2, 0)
        self.assertAlmostEqual(lo, 0.0569, places=4)
        self.assertAlmostEqual(hi, 0.3404, places=4)


class ShamirKnownAnswers(unittest.TestCase):
    def test_two_of_three_any_pair_recovers_the_secret(self):
        # f(x) = 7 + 3x gives the shares 10, 13 and 16.
        shares = {1: 10, 2: 13, 3: 16}
        for pair in ((1, 2), (1, 3), (2, 3)):
            with self.subTest(pair=pair):
                subset = {i: shares[i] for i in pair}
                self.assertEqual(tr.reconstruct_secret(subset, 2), 7)

    def test_three_of_three_quadratic(self):
        # f(x) = 5 + 2x + x^2 gives the shares 8, 13 and 20.
        self.assertEqual(tr.reconstruct_secret({1: 8, 2: 13, 3: 20}, 3), 5)

    def test_too_few_responders_fail_and_enough_succeed(self):
        self.assertFalse(tr.matched_reconstruction(5, 3, [1, 4], 12345))
        self.assertTrue(tr.matched_reconstruction(5, 3, [1, 4, 5], 12345))


class DecisionKnownAnswers(unittest.TestCase):
    def test_all_custodians_always_respond(self):
        # Every bound is 0.99500, which meets every p_min, so each group gets t = n.
        for group in tr.CONTEXT_ORDER:
            with self.subTest(group=group):
                decision = tr.decision_for_context(group, 5, 0.95, [5] * 1000)
                self.assertEqual(decision["selected_threshold"], 5)

    def test_no_custodian_ever_responds(self):
        # Every bound is 0, so every group is rejected for the availability reason.
        for group in tr.CONTEXT_ORDER:
            with self.subTest(group=group):
                decision = tr.decision_for_context(group, 5, 0.60, [0] * 1000)
                self.assertEqual(decision["decision"], "reject")
                self.assertEqual(
                    decision["rejection_reason"],
                    "wilson_lower_bound_below_policy_requirement",
                )

    def test_mixed_record_worked_by_hand(self):
        # 900 runs deliver 5 shares and 100 runs deliver 3, so t = 2, 3 have
        # 1000/1000 (bound 0.99500) and t = 4, 5 have 900/1000 (bound 0.87670).
        counts = [5] * 900 + [3] * 100
        low = tr.decision_for_context("low", 5, 0.80, counts)
        middle = tr.decision_for_context("middle", 5, 0.80, counts)
        high = tr.decision_for_context("high", 5, 0.80, counts)
        self.assertEqual(low["selected_threshold"], 5)  # 0.87670 >= 0.80
        self.assertEqual(middle["selected_threshold"], 3)  # only t = 3 reaches 0.90
        self.assertEqual(high["decision"], "reject")  # t >= 4 has 0.87670 < 0.95
        self.assertEqual(
            high["rejection_reason"], "wilson_lower_bound_below_policy_requirement"
        )


class ExactProbabilityKnownAnswers(unittest.TestCase):
    def test_paper_values_for_n5_q60(self):
        # r = 1 - 0.4^3 = 0.936; P(X >= 4) = 5 r^4 (1 - r) + r^5 = 0.964036
        self.assertAlmostEqual(exact_check.exact(5, 60, 4), 0.9640355, places=6)
        # P(X >= 5) = r^5 = 0.718421 (Section 5.2 reports 0.718)
        self.assertAlmostEqual(exact_check.exact(5, 60, 5), 0.7184214, places=6)
        self.assertAlmostEqual(tr.exact_completion(5, 4, 0.60), 0.9640355, places=6)

    def test_certain_delivery(self):
        # q = 100% means every custodian delivers, so any t <= n has probability 1.
        self.assertAlmostEqual(exact_check.exact(9, 100, 9), 1.0, places=12)


if __name__ == "__main__":
    unittest.main()
