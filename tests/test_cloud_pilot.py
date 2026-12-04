"""Cloud preparation contracts; no remote machines are contacted."""
import asyncio
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from cloud_transport import load_inventory, ssh_arguments, validate_run_id
from run_cloud_pilot import load_pilot, open_tunnel
from cloud_budget import estimate
from deploy_cloud_bundle import INSTALL

ROOT = Path(__file__).resolve().parents[1]


class CloudContractTests(unittest.TestCase):
    def test_example_cannot_execute(self):
        inventory = load_inventory(ROOT / "cloud/inventory.example.json", execute=False)
        self.assertEqual(len(inventory["nodes"]), 5)
        with self.assertRaisesRegex(ValueError, "author"):
            load_inventory(ROOT / "cloud/inventory.example.json", execute=True)

    def test_shell_run_ids_are_rejected(self):
        for value in ("", "../other", "a;id", "$(id)", "has space", "-option"):
            with self.assertRaises(ValueError):
                validate_run_id(value)
        self.assertEqual(validate_run_id("pilot-20261116-a"), "pilot-20261116-a")

    def test_ssh_is_explicit_and_fail_closed(self):
        inventory = load_inventory(ROOT / "cloud/inventory.example.json", execute=False)
        args = ssh_arguments(inventory, inventory["nodes"][0])
        for option in ("BatchMode=yes", "StrictHostKeyChecking=yes",
                       "IdentitiesOnly=yes", "ExitOnForwardFailure=yes"):
            self.assertIn(option, args)
        self.assertIn("-F", args)
        self.assertIn("/dev/null", args)
        self.assertNotIn("StrictHostKeyChecking=no", args)

    def test_pilot_is_not_formal_results(self):
        config = load_pilot(ROOT / "cloud/pilot.json")
        self.assertEqual(config["evidence_level"], "cloud-pilot-only")
        self.assertEqual(config["committees"], [5])

    def test_missing_quotation_is_not_free(self):
        with self.assertRaises(ValueError):
            estimate(json.loads((ROOT / "cloud/budget.template.json").read_text()))

    def test_budget_known_answer_uses_synthetic_rates(self):
        value = {"instance_count": 6, "hours": 48, "compute_per_instance_hour": .02,
                 "disk_total_per_hour": .01, "ipv4_total_per_hour": .03,
                 "egress_and_other_fixed": 1, "reserve_fraction": .2, "approved_cap": 11,
                 "official_quote_url": "synthetic-fixture", "quote_date": "2026-11-16",
                 "provider": "test-only", "region": "test-only", "currency": "USD"}
        self.assertEqual(estimate(value)["estimated_total"], 10.42)
        self.assertTrue(estimate(value)["within_supplied_cap"])


class BundleInstallTests(unittest.TestCase):
    def archive(self, name="scripts/example.py", contents=b"pass\n", expected=None):
        data = io.BytesIO()
        manifest = {"schema": "paper2-cloud-bundle/1",
                    "files": {name: expected or hashlib.sha256(contents).hexdigest()}}
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr(name, contents)
            archive.writestr("MANIFEST.json", json.dumps(manifest))
        return data.getvalue()

    def install(self, raw, root):
        return subprocess.run(
            [sys.executable, "-c", INSTALL, str(root), hashlib.sha256(raw).hexdigest()],
            input=raw, capture_output=True, timeout=5)

    def test_valid_archive_installs_and_existing_deployment_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "deployment"
            raw = self.archive()
            result = self.install(raw, root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((root / "scripts/example.py").read_bytes(), b"pass\n")
            result = self.install(raw, root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Refusing to overwrite", result.stderr)
            self.assertEqual((root / "scripts/example.py").read_bytes(), b"pass\n")

    def test_tampered_member_does_not_create_a_deployment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "deployment"
            result = self.install(self.archive(expected="0" * 64), root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Member hash mismatch", result.stderr)
            self.assertFalse(root.exists())

    def test_path_traversal_is_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "deployment"
            result = self.install(self.archive(name="../outside.py"), root)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(b"Unsafe archive path", result.stderr)
            self.assertFalse((Path(directory) / "outside.py").exists())
            self.assertFalse(root.exists())


class TunnelCancellationTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_acquisition_closes_the_new_tunnel(self):
        entered, release, closed = threading.Event(), threading.Event(), threading.Event()

        class PendingTunnel:
            def __init__(self, *args):
                entered.set()
                if not release.wait(2):
                    raise TimeoutError("Test did not release tunnel construction.")

            def close(self):
                closed.set()

        with patch("run_cloud_pilot.Tunnel", PendingTunnel):
            task = asyncio.create_task(open_tunnel({}, {}, Path("not-opened.log")))
            try:
                self.assertTrue(await asyncio.to_thread(entered.wait, 1))
                task.cancel()
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await task
                self.assertTrue(closed.is_set())
            finally:
                release.set()
                if not task.done():
                    await task


if __name__ == "__main__":
    unittest.main()
