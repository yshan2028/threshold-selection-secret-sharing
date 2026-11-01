#!/usr/bin/env python3
"""Evaluate the fixed thresholds t = 5, ceil(0.6n) and ceil(0.8n) on the 30 blocks.

Uses the same calibration, held-out trials and bootstrap draws as
primary_run.py, so the t = 5 results must equal primary/summary.csv; the
script checks this before writing. Writes cells.csv, summary.csv,
context_outcomes.csv and run_record.json to --output-dir.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from random import Random

import threshold_rule as tr


def bootstrap_all(rows_by_context, contexts, n, q_pct, resamples, base_seed):
    """Run-block bootstrap with the same draws as tr.bootstrap_delta."""
    if not contexts:
        return {name: (None, None) for name in tr.FIXED_BASELINES}
    rng = Random(tr.bootstrap_seed(n, q_pct, base_seed))
    deltas = {name: [] for name in tr.FIXED_BASELINES}
    for _ in range(resamples):
        rule_means = []
        fixed_means = {name: [] for name in tr.FIXED_BASELINES}
        for context in contexts:
            rows = rows_by_context[context]
            sampled = [rows[rng.randrange(len(rows))] for _ in rows]
            rule_means.append(
                sum(float(r["conditioned_success"]) for r in sampled) / len(sampled)
            )
            for name in tr.FIXED_BASELINES:
                fixed_means[name].append(
                    sum(float(r[f"{name}_success"]) for r in sampled) / len(sampled)
                )
        rule = sum(rule_means) / len(rule_means)
        for name in tr.FIXED_BASELINES:
            fixed = sum(fixed_means[name]) / len(fixed_means[name])
            deltas[name].append((rule - fixed) * 100)
    return {
        name: (tr.percentile(v, 0.025), tr.percentile(v, 0.975))
        for name, v in deltas.items()
    }


def trial_rows(n, q, q_pct, decisions, heldout_runs, policy, base_seed):
    rows = []
    for run in range(heldout_runs):
        for ci, context in enumerate(tr.CONTEXT_ORDER):
            rng = Random(tr.heldout_seed(n, q_pct, run, ci, base_seed))
            responders, _ = tr.simulate_response_schedule(rng, n, q, policy)
            material = int(tr.stable_material_id(n, q_pct, run, ci), 16)
            selected = decisions[context]["selected_threshold"]
            row = {
                "n": n,
                "q_pct": q_pct,
                "run": run,
                "context": context,
                "response_count": len(responders),
                "conditioned_threshold": selected,
                "conditioned_success": (
                    None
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
                row[f"{name}_threshold"] = t
                row[f"{name}_success"] = int(
                    tr.matched_reconstruction(n, t, responders, material)
                )
            rows.append(row)
    return rows


def run(
    data_path,
    manifest_path,
    base_seed,
    primary_dir,
    output_dir,
    calibration_runs=tr.CALIBRATION_RUNS,
    heldout_runs=tr.HELDOUT_RUNS,
    resamples=tr.BOOTSTRAP_RESAMPLES,
    policy="union_once",
):
    workload, manifest = tr.load_checked_workload(data_path, manifest_path)
    decisions = tr.calibrate_all(base_seed, calibration_runs, policy)
    total_weight = sum(workload.context_counts.values())

    cells, summaries, context_rows = [], [], []
    for n in tr.COMMITTEE_SIZES:
        for q in tr.RESPONSE_PROBABILITIES:
            q_pct = int(round(q * 100))
            cell_decisions = decisions[(n, q_pct)]
            rows = trial_rows(
                n, q, q_pct, cell_decisions, heldout_runs, policy, base_seed
            )
            cells.extend(rows)
            rows_by_context = {c: [] for c in tr.CONTEXT_ORDER}
            for row in rows:
                if row["conditioned_success"] is not None:
                    rows_by_context[row["context"]].append(row)

            selected = [
                c
                for c in tr.CONTEXT_ORDER
                if cell_decisions[c]["selected_threshold"] is not None
            ]
            common = [r for r in rows if r["conditioned_success"] is not None]
            rule_successes = sum(r["conditioned_success"] for r in common)
            intervals = bootstrap_all(
                rows_by_context, selected, n, q_pct, resamples, base_seed
            )
            out = {
                "base_seed": base_seed,
                "n": n,
                "q_pct": q_pct,
                "selected_contexts": "|".join(selected),
                "decision_coverage": (
                    sum(workload.context_counts[c] for c in selected) / total_weight
                ),
                "common_trials": len(common),
                "all_trials": len(rows),
                "selector_successes": rule_successes,
                "selector_completion": (
                    rule_successes / len(common) if common else None
                ),
            }
            for name in tr.FIXED_BASELINES:
                f_all = sum(r[f"{name}_success"] for r in rows)
                f_common = sum(r[f"{name}_success"] for r in common)
                out[f"{name}_threshold"] = tr.fixed_threshold(name, n)
                out[f"{name}_successes_all"] = f_all
                out[f"{name}_completion_all"] = f_all / len(rows)
                out[f"{name}_successes_common"] = f_common
                out[f"{name}_completion_common"] = (
                    f_common / len(common) if common else None
                )
                # Same operation order as delta_percentage_points in primary_run.py.
                out[f"{name}_delta_pp"] = (
                    (rule_successes / len(common) - f_common / len(common)) * 100
                    if common
                    else None
                )
                out[f"{name}_ci_low_pp"], out[f"{name}_ci_high_pp"] = intervals[name]
            summaries.append(out)

            for c in tr.CONTEXT_ORDER:
                context_trials = [r for r in rows if r["context"] == c]
                d = cell_decisions[c]
                outcome = {
                    "base_seed": base_seed,
                    "n": n,
                    "q_pct": q_pct,
                    "context": c,
                    "p_min": d["p_min"],
                    "decision": d["decision"],
                    "selected_threshold": d["selected_threshold"],
                    "rejection_reason": d["rejection_reason"],
                    "trials": len(context_trials),
                    "selector_successes": (
                        None
                        if d["selected_threshold"] is None
                        else sum(r["conditioned_success"] for r in context_trials)
                    ),
                }
                for name in tr.FIXED_BASELINES:
                    outcome[f"{name}_successes"] = sum(
                        r[f"{name}_success"] for r in context_trials
                    )
                context_rows.append(outcome)

    check_against_primary(primary_dir, cells, summaries)

    output_dir.mkdir(parents=True, exist_ok=True)
    tr.write_csv(output_dir / "cells.csv", cells)
    tr.write_csv(output_dir / "summary.csv", summaries)
    tr.write_csv(output_dir / "context_outcomes.csv", context_rows)
    record = {
        "base_seed": base_seed,
        "module_sha256": tr.sha256_file(Path(tr.__file__)),
        "script_sha256": tr.sha256_file(Path(__file__)),
        "data_sha256": manifest["local_file"]["sha256"],
        "calibration_runs": calibration_runs,
        "heldout_runs": heldout_runs,
        "bootstrap_resamples": resamples,
        "bootstrap_unit": "run_block_within_context",
        "response_slot_policy": policy,
        "comparators": {
            name: [tr.fixed_threshold(name, n) for n in tr.COMMITTEE_SIZES]
            for name in tr.FIXED_BASELINES
        },
        "t5_check": (
            "passed (selector and t=5 per-trial outcomes, deltas and bootstrap "
            "intervals equal primary/summary.csv)"
        ),
    }
    (output_dir / "run_record.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )


def check_against_primary(primary_dir, cells, summaries):
    """The selector and t = 5 results must equal those of primary_run.py."""
    primary_cells = tr.read_csv(primary_dir / "analysis_cells.csv")
    tr.require(len(primary_cells) == len(cells), "trial count differs from primary")
    for p, c in zip(primary_cells, cells):
        key = (c["n"], c["q_pct"], c["run"], c["context"])
        tr.require(
            (int(p["n"]), int(p["q_pct"]), int(p["run"]), p["context"]) == key,
            f"trial order differs at {key}",
        )
        tr.require(
            int(p["response_count"]) == c["response_count"],
            f"responses differ at {key}",
        )
        tr.require(int(p["fixed_success"]) == c["t5_success"], f"t=5 differs at {key}")
        rule = (
            None if c["conditioned_success"] is None else str(c["conditioned_success"])
        )
        tr.require((p["conditioned_success"] or None) == rule, f"rule differs at {key}")
    primary_summary = tr.read_csv(primary_dir / "summary.csv")
    for p, s in zip(primary_summary, summaries):
        key = (s["n"], s["q_pct"])
        tr.require(int(p["common_trials"]) == s["common_trials"], f"trials at {key}")
        tr.require(
            float(p["delta_percentage_points"]) == s["t5_delta_pp"], f"delta at {key}"
        )
        tr.require(
            float(p["bootstrap_ci_low_percentage_points"]) == s["t5_ci_low_pp"],
            f"interval at {key}",
        )
        tr.require(
            float(p["bootstrap_ci_high_percentage_points"]) == s["t5_ci_high_pp"],
            f"interval at {key}",
        )
        tr.require(
            float(p["fixed_completion"]) == s["t5_completion_all"],
            f"t=5 completion at {key}",
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-seed", type=int, default=tr.BASE_SEED)
    parser.add_argument(
        "--primary-dir",
        type=Path,
        required=True,
        help="output folder of primary_run.py for the same seed",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--data-path", type=Path, default=tr.DATA_PATH)
    parser.add_argument("--manifest-path", type=Path, default=tr.MANIFEST_PATH)
    args = parser.parse_args()
    run(
        args.data_path,
        args.manifest_path,
        args.base_seed,
        args.primary_dir,
        args.output_dir,
    )
    print("fixed baselines done", args.base_seed)


if __name__ == "__main__":
    main()
