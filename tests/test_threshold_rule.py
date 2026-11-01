"""Unit tests for scripts/threshold_rule.py."""

import sys
import unittest
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import threshold_rule as tr  # noqa: E402


class ResponseScheduleTests(unittest.TestCase):
    def test_schedule_is_bounded_and_reproducible(self):
        first = tr.simulate_response_schedule(Random(77), 9, 0.8)
        second = tr.simulate_response_schedule(Random(77), 9, 0.8)
        self.assertEqual(first, second)
        responders, slot_counts = first
        self.assertLessEqual(len(responders), 9)
        self.assertEqual(sum(slot_counts), len(responders))
        self.assertEqual(len(slot_counts), tr.RESPONSE_SLOTS)

    def test_union_once_counts_each_custodian_at_most_once(self):
        for seed in range(20):
            responders, slot_counts = tr.simulate_response_schedule(
                Random(seed), 15, 0.6, "union_once"
            )
            self.assertEqual(len(responders), len(set(responders)))
            self.assertEqual(sum(slot_counts), len(responders))
            self.assertEqual(responders, sorted(responders))

    def test_all_slot_policies_run_and_unknown_policy_fails(self):
        for policy in tr.RESPONSE_SLOT_POLICIES:
            responders, slot_counts = tr.simulate_response_schedule(
                Random(77), 9, 0.8, policy
            )
            self.assertLessEqual(len(responders), 9)
            self.assertEqual(len(slot_counts), tr.RESPONSE_SLOTS)
        with self.assertRaises(ValueError):
            tr.simulate_response_schedule(Random(77), 9, 0.8, "implicit")

    def test_slot_count_can_be_changed(self):
        _, slot_counts = tr.simulate_response_schedule(Random(1), 5, 0.5, slots=4)
        self.assertEqual(len(slot_counts), 4)


class SeedTests(unittest.TestCase):
    def test_seed_derivation_is_stable(self):
        self.assertEqual(tr.calibration_seed(5, 60), 21310988)
        self.assertEqual(tr.heldout_seed(5, 60, 0, 0), 22316928)
        self.assertEqual(tr.heldout_seed(5, 60, 29, 2), 22317220)
        self.assertEqual(tr.bootstrap_seed(5, 60), 23310988)

    def test_seed_derivation_uses_the_base_seed(self):
        second = 20261010
        self.assertEqual(tr.calibration_seed(5, 60, second), 21311070)
        self.assertEqual(tr.heldout_seed(5, 60, 0, 0, second), 22317010)
        self.assertEqual(tr.bootstrap_seed(5, 60, second), 23311070)
        self.assertNotEqual(
            tr.heldout_seed(5, 60, 0, 0), tr.heldout_seed(5, 60, 0, 0, second)
        )


class DecisionTests(unittest.TestCase):
    def test_wilson_lower_bound_is_ordered(self):
        all_fail = tr.wilson_lower(0, 1000, 0.01)
        all_success = tr.wilson_lower(1000, 1000, 0.01)
        self.assertGreaterEqual(all_fail, 0.0)
        self.assertLessEqual(all_success, 1.0)
        self.assertLess(all_fail, all_success)

    def test_selects_largest_feasible_threshold(self):
        decision = tr.decision_for_context("low", 5, 0.8, [5] * 1000)
        self.assertEqual(decision["decision"], "select")
        self.assertEqual(decision["selected_threshold"], 5)
        self.assertIsNone(decision["rejection_reason"])

    def test_rejects_when_minimum_is_unreachable(self):
        decision = tr.decision_for_context("middle", 5, 0.8, [2] * 1000)
        self.assertEqual(decision["decision"], "reject")
        self.assertIsNone(decision["selected_threshold"])
        self.assertEqual(
            decision["rejection_reason"], "wilson_lower_bound_below_policy_requirement"
        )

    def test_rejects_incomplete_calibration(self):
        decision = tr.decision_for_context("middle", 5, 0.8, [])
        self.assertEqual(decision["decision"], "reject")
        self.assertEqual(decision["rejection_reason"], "incomplete_calibration_record")
        self.assertEqual(decision["candidate_evaluations"], [])

    def test_rejects_invalid_candidate_domain(self):
        decision = tr.decision_for_context("middle", 1, 0.8, [1])
        self.assertEqual(decision["decision"], "reject")
        self.assertEqual(decision["rejection_reason"], "invalid_candidate_domain")

    def test_policy_version_is_recorded_and_unknown_versions_reject(self):
        decision = tr.decision_for_context("low", 5, 0.8, [5] * 1000, tr.POLICY_VERSION)
        self.assertEqual(decision["policy_version"], tr.POLICY_VERSION)
        unknown = tr.decision_for_context("low", 5, 0.8, [5] * 1000, "other-policy")
        self.assertEqual(unknown["decision"], "reject")
        self.assertEqual(unknown["rejection_reason"], "invalid_policy_version")

    def test_policy_and_alpha_can_be_overridden(self):
        policy = {c: dict(v) for c, v in tr.CONTEXT_POLICY.items()}
        policy["low"]["p_min"] = 0.99
        counts = [5] * 900 + [3] * 100
        decision = tr.decision_for_context(
            "low", 5, 0.8, counts, family_alpha=0.10, context_policy=policy
        )
        self.assertEqual(decision["p_min"], 0.99)
        self.assertEqual(decision["selected_threshold"], 3)
        self.assertEqual(tr.CONTEXT_POLICY["low"]["p_min"], 0.80)

    def test_context_boundaries_are_deterministic(self):
        tertiles = {"low_upper": 10.0, "middle_upper": 20.0}
        self.assertEqual(tr.context_for_value(10.0, tertiles), "low")
        self.assertEqual(tr.context_for_value(10.01, tertiles), "middle")
        self.assertEqual(tr.context_for_value(20.0, tertiles), "middle")
        self.assertEqual(tr.context_for_value(20.01, tertiles), "high")


class ShamirTests(unittest.TestCase):
    def test_reconstruction_requires_and_satisfies_threshold(self):
        secret = 123456789
        shares = tr.share_secret(secret, n=7, threshold=4, rng=Random(21))
        self.assertEqual(
            tr.reconstruct_secret(dict(list(shares.items())[:4]), 4), secret
        )
        with self.assertRaises(ValueError):
            tr.reconstruct_secret(dict(list(shares.items())[:3]), 4)

    def test_polynomial_coefficients_can_be_zero(self):
        class ZeroCoefficientRng:
            def randrange(self, start, stop):
                if (start, stop) != (0, tr.FIELD_PRIME):
                    raise AssertionError("coefficients must be drawn from [0, p)")
                return 0

        shares = tr.share_secret(17, n=3, threshold=2, rng=ZeroCoefficientRng())
        self.assertEqual(shares, {1: 17, 2: 17, 3: 17})


class BootstrapTests(unittest.TestCase):
    def test_no_selected_context_gives_no_interval(self):
        self.assertEqual(tr.bootstrap_delta({}, [], 5, 80, 25), (None, None))

    def test_identical_outcomes_give_a_zero_interval(self):
        rows = {
            c: [
                {"conditioned_success": r % 2, "fixed_success": r % 2} for r in range(4)
            ]
            for c in ("low", "middle")
        }
        self.assertEqual(
            tr.bootstrap_delta(rows, ["low", "middle"], 5, 80, 25), (0.0, 0.0)
        )

    def test_both_units_run_and_unknown_unit_fails(self):
        rows = {
            "low": [
                {"conditioned_success": 1, "fixed_success": 0},
                {"conditioned_success": 0, "fixed_success": 0},
            ]
        }
        for unit in tr.BOOTSTRAP_UNITS:
            self.assertEqual(len(tr.bootstrap_delta(rows, ["low"], 5, 80, 20, unit)), 2)
        with self.assertRaises(ValueError):
            tr.bootstrap_delta(rows, ["low"], 5, 80, 20, "implicit")

    def test_percentile_matches_linear_interpolation(self):
        self.assertEqual(tr.percentile([4.0, 1.0, 3.0, 2.0], 0.5), 2.5)
        self.assertEqual(tr.percentile([1.0, 2.0, 3.0], 0.0), 1.0)


if __name__ == "__main__":
    unittest.main()
