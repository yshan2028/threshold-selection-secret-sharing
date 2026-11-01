"""Tests for scripts/compare_outputs.py: any changed value or file must fail."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import compare_outputs  # noqa: E402

try:
    from PIL import Image

    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

CELLS = "n,q_pct,context,selected_threshold\n5,60,low,4\n5,60,high,\n"
RECORD = {
    "candidate_evaluations": [
        {"threshold": 4, "successes": 1000, "trials": 1000, "wilson_lower": 0.995}
    ],
    "policy_version": "policy-v1",
    "base_seed": 20260928,
}
RUN_RECORD = {
    "environment": {"elapsed_seconds": 9.5, "python": "3.12.15"},
    "specification": {"base_seed": 20260928},
}
CHECKS = "Python 3.12.15 SciPy 1.18.1 statsmodels 0.15.0\nmax diff 1e-16\n"


class CompareOutputsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.old, self.new = base / "retained", base / "rerun"
        for d in (self.old, self.new):
            (d / "primary/seed1").mkdir(parents=True)
            (d / "primary/seed1/cells.csv").write_text(CELLS)
            (d / "primary/seed1/decision_records.json").write_text(json.dumps(RECORD))
            (d / "primary/seed1/run_record.json").write_text(json.dumps(RUN_RECORD))
            (d / "independent_checks.txt").write_text(CHECKS)
            (d / "notes.txt").write_text("exact text\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        (self.new / rel).write_text(text)

    def run_compare(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return compare_outputs.main([str(self.old), str(self.new)])

    def test_identical_folders_pass(self):
        self.assertEqual(self.run_compare(), 0)

    def test_run_time_field_may_differ(self):
        record = dict(
            RUN_RECORD, environment={"elapsed_seconds": 81.0, "python": "3.12.3"}
        )
        self.write("primary/seed1/run_record.json", json.dumps(record))
        self.assertEqual(self.run_compare(), 0)

    def test_version_line_may_differ(self):
        self.write("independent_checks.txt", CHECKS.replace("1.18.1", "1.15.1"))
        self.assertEqual(self.run_compare(), 0)

    def test_changed_check_result_fails(self):
        self.write("independent_checks.txt", CHECKS.replace("1e-16", "2e-16"))
        self.assertEqual(self.run_compare(), 1)

    def test_changed_threshold_fails(self):
        self.write("primary/seed1/cells.csv", CELLS.replace("low,4", "low,5"))
        self.assertEqual(self.run_compare(), 1)

    def test_missing_file_fails(self):
        (self.new / "notes.txt").unlink()
        self.assertEqual(self.run_compare(), 1)

    def test_extra_file_fails(self):
        self.write("extra.txt", "not retained\n")
        self.assertEqual(self.run_compare(), 1)

    def test_changed_candidate_success_count_fails(self):
        record = json.loads(json.dumps(RECORD))
        record["candidate_evaluations"][0]["successes"] = 0
        self.write("primary/seed1/decision_records.json", json.dumps(record))
        self.assertEqual(self.run_compare(), 1)

    def test_changed_seed_or_policy_fails(self):
        for key, value in (("base_seed", 1), ("policy_version", "other")):
            with self.subTest(key=key):
                record = dict(RECORD, **{key: value})
                self.write("primary/seed1/decision_records.json", json.dumps(record))
                self.assertEqual(self.run_compare(), 1)

    def test_changed_seed_in_run_record_fails(self):
        record = dict(RUN_RECORD, specification={"base_seed": 1})
        self.write("primary/seed1/run_record.json", json.dumps(record))
        self.assertEqual(self.run_compare(), 1)

    def test_changed_text_fails(self):
        self.write("notes.txt", "other text\n")
        self.assertEqual(self.run_compare(), 1)

    @unittest.skipUnless(HAVE_PIL, "Pillow is not installed")
    def test_png_tolerance(self):
        def save(folder, shade, size=(4, 4)):
            Image.new("RGBA", size, (shade, 0, 0, 255)).save(folder / "fig.png")

        save(self.old, 100)
        for shade, size, expected in (
            (101, (4, 4), 0),
            (110, (4, 4), 1),
            (100, (5, 4), 1),
        ):
            with self.subTest(shade=shade, size=size):
                save(self.new, shade, size)
                self.assertEqual(self.run_compare(), expected)

    def test_missing_folder_fails(self):
        with contextlib.redirect_stdout(io.StringIO()):
            missing = str(self.old) + "-absent"
            self.assertEqual(compare_outputs.main([str(self.old), missing]), 1)


if __name__ == "__main__":
    unittest.main()
