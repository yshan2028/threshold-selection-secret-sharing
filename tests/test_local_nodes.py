"""Known-answer, validation and real loopback tests for the local preflight."""
import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from local_nodes_comparators import calibrated, eq12, objective, risk_score
from local_nodes_service import Node, rpc, share_digest, validate_bundle
from run_local_nodes import load_config, make_plan
import threshold_rule as rule


class ComparatorTests(unittest.TestCase):
    def test_risk_defaults_have_known_answers(self):
        self.assertEqual(risk_score([0] * 5, [0] * 5), 0)
        self.assertAlmostEqual(risk_score([.5] * 5, [.5] * 5), .525)
        self.assertEqual(risk_score([1] * 5, [1] * 5), 1)
        self.assertAlmostEqual(risk_score([1, 0, 1, 0, 0], [1, 0, 1, 0, 0]), .55)

    def test_eq12_is_fallback_not_objective(self):
        self.assertEqual(eq12(9, 3, 0), 3)
        self.assertEqual(eq12(9, 3, .5), 6)
        self.assertEqual(eq12(9, 5, .5, high=True), 8)
        self.assertEqual(eq12(9, 5, 1, high=True), 9)
        self.assertEqual(eq12(5, 2, 0, redistribute=True, long=True), 4)

    def test_full_objective_requires_explicit_costs(self):
        with self.assertRaisesRegex(ValueError, "cost"):
            objective(9, 3, .5, latency=None, penalty=None)
        with self.assertRaises(ValueError):
            objective(9, 3, .5, latency={6: 1}, penalty={6: 0})
        costs = {t: 1.0 for t in range(2, 10)}
        chosen, values = objective(9, 3, 0, latency=costs, penalty=costs)
        self.assertIn(chosen, range(3, 10))
        self.assertEqual(set(values), set(range(3, 10)))

    def test_invalid_parameters_fail(self):
        for value in (-.1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                eq12(9, 3, value)
        with self.assertRaises(ValueError):
            risk_score([0] * 4, [0] * 5)
        with self.assertRaises(ValueError):
            calibrated("high", 9, [10])
        with self.assertRaises(ValueError):
            calibrated("high", 9, [])

    def test_calibration_uses_no_test_outcomes(self):
        self.assertEqual(calibrated("high", 9, [9] * 128)["threshold"], 9)
        self.assertIsNone(calibrated("high", 9, [3] * 128)["threshold"])
        self.assertEqual(calibrated("low", 5, [4] * 128)["threshold"], 4)

    def test_adapter_matches_existing_selector(self):
        for n in (5, 9):
            counts = [n, n, n - 1, max(0, n - 2)] * 32
            for context in rule.CONTEXT_ORDER:
                expected = rule.decision_for_context(context, n, .5, counts)
                self.assertEqual(calibrated(context, n, counts)["threshold"],
                                 expected["selected_threshold"])


class PlanTests(unittest.TestCase):
    def test_plan_is_fixed_disjoint_and_complete(self):
        config = load_config(Path(__file__).resolve().parents[1] / "config/local_nodes_preflight.json")
        first = make_plan(config)
        self.assertEqual(first, make_plan(config))
        self.assertEqual(len(first), 4256)
        ids = {item["request"] for item in first}
        nonces = {item["nonce"] for item in first}
        self.assertEqual(len(ids), len(first))
        self.assertEqual(len(nonces), len(first))
        self.assertNotEqual(first[0]["nonce"], first[128]["nonce"])


class ValidationTests(unittest.TestCase):
    def test_rejects_wrong_request_duplicate_identity_and_value(self):
        request = "test-1"
        shares = {"arm": {"x": 1, "y": "123"}}
        digest = share_digest(request, "nonce", "arm", shares["arm"])
        expected = {"arm": digest}
        response = {"ok": True, "node": 1, "request": request,
                    "nonce": "nonce", "shares": shares}
        self.assertEqual(validate_bundle(response, 1, request, "nonce", expected),
                         {"arm": shares["arm"]})
        for key, value in (("node", 2), ("request", "other"), ("nonce", "other")):
            with self.assertRaises(ValueError):
                validate_bundle({**response, key: value}, 1, request, "nonce", expected)
        with self.assertRaises(ValueError):
            validate_bundle({**response, "shares": {"arm": {"x": 1, "y": "124"}}},
                            1, request, "nonce", expected)

    def test_calibration_cannot_pass_without_token(self):
        response = {"ok": True, "node": 1, "request": "c", "nonce": "n",
                    "shares": {}}
        self.assertEqual(validate_bundle(response, 1, "c", "n", {}), {})
        with self.assertRaises(ValueError):
            validate_bundle(response, 1, "c", "n", {"probe": "missing"})

    def test_noncanonical_and_out_of_field_values_fail(self):
        for share in ({"x": True, "y": "17"}, {"x": 1, "y": "017"},
                      {"x": 1, "y": str(rule.FIELD_PRIME)}, {"x": 1, "y": "-1"}):
            response = {"ok": True, "node": 1, "request": "r", "nonce": "n",
                        "shares": {"a": share}}
            expected = {"a": share_digest("r", "n", "a", share)}
            with self.assertRaises(ValueError):
                validate_bundle(response, 1, "r", "n", expected)


class ServiceTests(unittest.TestCase):
    def test_faults_are_observed_over_tcp(self):
        node = Node.start(1)
        async def exchange():
            for kind in ("invalid_share", "duplicate_identity", "omission", "ok"):
                share = {"x": 1, "y": "17"}
                await rpc(node, {"op": "prepare", "request": kind, "nonce": "n",
                                 "shares": {"a": share},
                                 "fault": {"kind": kind, "delay_ms": 0}}, 1)
                payload = {"op": "release", "request": kind, "nonce": "n"}
                if kind == "omission":
                    with self.assertRaises(ConnectionError):
                        await rpc(node, payload, 1)
                else:
                    result = await rpc(node, payload, 1)
                    expected = {"a": share_digest(kind, "n", "a", share)}
                    if kind == "ok":
                        validate_bundle(result, 1, kind, "n", expected)
                    else:
                        with self.assertRaises(ValueError):
                            validate_bundle(result, 1, kind, "n", expected)
            await rpc(node, {"op": "prepare", "request": "slow", "nonce": "n",
                             "shares": {"a": {"x": 1, "y": "17"}},
                             "fault": {"kind": "ok", "delay_ms": 100}}, 1)
            with self.assertRaises(asyncio.TimeoutError):
                await rpc(node, {"op": "release", "request": "slow", "nonce": "n"}, .01)
        try:
            asyncio.run(exchange())
        finally:
            node.stop()

    def test_real_process_roundtrip_and_restart(self):
        node = Node.start(1)
        try:
            first_pid = node.process.pid

            async def exchange():
                await rpc(node, {"op": "prepare", "request": "r", "nonce": "n",
                                 "shares": {"a": {"x": 1, "y": "17"}},
                                 "fault": {"kind": "ok", "delay_ms": 0}}, 1)
                return await rpc(node, {"op": "release", "request": "r",
                                        "nonce": "n"}, 1)

            result = asyncio.run(exchange())
            self.assertEqual(result["shares"]["a"]["y"], "17")
            node.stop(force=True)
            self.assertFalse(node.process.is_alive())
            node = Node.start(1, port=node.port)
            self.assertNotEqual(first_pid, node.process.pid)
        finally:
            node.stop()
        self.assertFalse(node.process.is_alive())


if __name__ == "__main__":
    unittest.main()
