#!/usr/bin/env python3
"""Run 1,000 held-out run blocks per context cell for the rule and fixed thresholds.

Seeds are derived as in primary_run.py, so runs 0-29 repeat the 30-block
trials; the script checks them against primary/ and fixed_baselines/ before
writing. Writes trials.csv, decisions.csv and run_record.json to --output-dir.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from random import Random

import threshold_rule as tr

HELDOUT_RUNS = 1000


def run(
    data_path,
    manifest_path,
    base_seed,
    heldout_runs,
    primary_dir,
    baselines_dir,
    output_dir,
):
    started = time.perf_counter()
    workload, manifest = tr.load_checked_workload(data_path, manifest_path)
    decisions = tr.calibrate_all(base_seed, tr.CALIBRATION_RUNS)

    trials = []
    for n in tr.COMMITTEE_SIZES:
        for q in tr.RESPONSE_PROBABILITIES:
            q_pct = int(round(q * 100))
            for run_index in range(heldout_runs):
                for ci, context in enumerate(tr.CONTEXT_ORDER):
                    rng = Random(tr.heldout_seed(n, q_pct, run_index, ci, base_seed))
                    responders, _ = tr.simulate_response_schedule(rng, n, q)
                    material = int(tr.stable_material_id(n, q_pct, run_index, ci), 16)
                    selected = decisions[(n, q_pct)][context]["selected_threshold"]
                    row = {
                        "n": n,
                        "q_pct": q_pct,
                        "run": run_index,
                        "context": context,
                        "response_count": len(responders),
                        "selector_threshold": "" if selected is None else selected,
                        "selector_success": (
                            ""
                            if selected is None
                            else int(
                                tr.matched_reconstruction(
                                    n, int(selected), responders, material
                                )
                            )
                        ),
                    }
                    for name in tr.FIXED_BASELINES:
                        t = tr.fixed_threshold(name, n)
                        row[f"{name}_success"] = int(
                            tr.matched_reconstruction(n, t, responders, material)
                        )
                    trials.append(row)

    check_first_runs(trials, primary_dir, baselines_dir)

    output_dir.mkdir(parents=True, exist_ok=True)
    tr.write_csv(output_dir / "trials.csv", trials)
    decision_rows = []
    for (n, q_pct), by_context in decisions.items():
        for c in tr.CONTEXT_ORDER:
            d = by_context[c]
            selected = d["selected_threshold"]
            decision_rows.append(
                {
                    "n": n,
                    "q_pct": q_pct,
                    "context": c,
                    "minimum_threshold": d["minimum_threshold"],
                    "p_min": d["p_min"],
                    "decision": d["decision"],
                    "selected_threshold": "" if selected is None else selected,
                    "rejection_reason": d["rejection_reason"] or "",
                }
            )
    tr.write_csv(output_dir / "decisions.csv", decision_rows)
    record = {
        "base_seed": base_seed,
        "heldout_runs_per_context_cell": heldout_runs,
        "calibration_runs": tr.CALIBRATION_RUNS,
        "family_alpha": tr.FAMILY_ALPHA,
        "response_slots": tr.RESPONSE_SLOTS,
        "module_sha256": tr.sha256_file(Path(tr.__file__)),
        "script_sha256": tr.sha256_file(Path(__file__)),
        "data_sha256": manifest["local_file"]["sha256"],
        "heldout_context_counts": workload.context_counts,
        "first_30_runs_check": (
            "passed (response counts, selector, t5, ceil(0.6n), ceil(0.8n) "
            "outcomes equal the 30-block records)"
        ),
        "python": sys.version,
        "elapsed_seconds": time.perf_counter() - started,
    }
    (output_dir / "run_record.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )


def check_first_runs(trials, primary_dir, baselines_dir):
    """Runs 0-29 must equal the trials in primary/ and fixed_baselines/."""
    primary = tr.read_csv(primary_dir / "analysis_cells.csv")
    baselines = tr.read_csv(baselines_dir / "cells.csv")
    first = [t for t in trials if t["run"] < tr.HELDOUT_RUNS]
    tr.require(
        len(first) == len(primary) == len(baselines),
        "the 30-block trial counts do not match",
    )
    for t, p, b in zip(first, primary, baselines):
        key = (t["n"], t["q_pct"], t["run"], t["context"])
        tr.require(
            key == (int(p["n"]), int(p["q_pct"]), int(p["run"]), p["context"]),
            f"trial order differs at {key}",
        )
        tr.require(
            t["response_count"] == int(p["response_count"]), f"responses at {key}"
        )
        tr.require(
            str(t["selector_success"]) == (p["conditioned_success"] or ""),
            f"rule outcome at {key}",
        )
        tr.require(t["t5_success"] == int(p["fixed_success"]), f"t=5 at {key}")
        for name in ("t_ceil06n", "t_ceil08n"):
            tr.require(
                t[f"{name}_success"] == int(b[f"{name}_success"]), f"{name} at {key}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-seed", type=int, default=tr.BASE_SEED)
    parser.add_argument(
        "--heldout-runs",
        type=int,
        default=HELDOUT_RUNS,
        help="run blocks per context cell (default: %(default)s)",
    )
    parser.add_argument(
        "--primary-dir",
        type=Path,
        required=True,
        help="output folder of primary_run.py for the same seed",
    )
    parser.add_argument(
        "--baselines-dir",
        type=Path,
        required=True,
        help="output folder of fixed_baselines.py for the same seed",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--data-path", type=Path, default=tr.DATA_PATH)
    parser.add_argument("--manifest-path", type=Path, default=tr.MANIFEST_PATH)
    args = parser.parse_args()
    run(
        args.data_path,
        args.manifest_path,
        args.base_seed,
        args.heldout_runs,
        args.primary_dir,
        args.baselines_dir,
        args.output_dir,
    )
    print("held-out trials done", args.base_seed)


if __name__ == "__main__":
    main()
