#!/usr/bin/env python3
"""Calibrate the rule and compare it with t = 5 on 30 held-out run blocks.

Writes calibration_records.json, decision_records.{json,csv},
analysis_cells.csv (one row per trial), summary.csv (one row per n, q) and
run_record.json to --output-dir. The comparison is a logical simulation; no
distributed protocol is run.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from random import Random

import threshold_rule as tr

OUTPUT_FILES = (
    "calibration_records.json",
    "decision_records.json",
    "decision_records.csv",
    "analysis_cells.csv",
    "summary.csv",
)


def heldout_cell(n, q, q_pct, decisions, workload, heldout_runs, policy, base_seed):
    """Run the matched trials of one (n, q) condition."""
    rows: list[dict[str, object]] = []
    rows_by_context: dict[str, list[dict[str, object]]] = {
        context: [] for context in tr.CONTEXT_ORDER
    }
    for run in range(heldout_runs):
        for context_index, context in enumerate(tr.CONTEXT_ORDER):
            rng = Random(tr.heldout_seed(n, q_pct, run, context_index, base_seed))
            responders, slot_new_counts = tr.simulate_response_schedule(
                rng, n, q, policy
            )
            decision = decisions[context]
            threshold = decision["selected_threshold"]
            material_id = tr.stable_material_id(n, q_pct, run, context_index)
            material = int(material_id, 16)
            conditioned_success = (
                None
                if threshold is None
                else int(
                    tr.matched_reconstruction(n, int(threshold), responders, material)
                )
            )
            fixed_success = int(
                tr.matched_reconstruction(n, tr.FIXED_THRESHOLD, responders, material)
            )
            row = {
                "n": n,
                "q": q,
                "q_pct": q_pct,
                "run": run,
                "context": context,
                "context_weight": workload.context_counts[context],
                "conditioned_threshold": threshold,
                "conditioned_decision": decision["decision"],
                "fixed_threshold": tr.FIXED_THRESHOLD,
                "response_count": len(responders),
                "slot_new_response_counts": "|".join(str(v) for v in slot_new_counts),
                "material_id": material_id,
                "conditioned_success": conditioned_success,
                "fixed_success": fixed_success,
            }
            rows.append(row)
            if conditioned_success is not None:
                rows_by_context[context].append(row)
    return rows, rows_by_context


def summarize_cell(n, q, q_pct, rows, rows_by_context, decisions, workload, args):
    """Coverage, completion and the bootstrap interval for one (n, q)."""
    selected = [
        c for c in tr.CONTEXT_ORDER if decisions[c]["selected_threshold"] is not None
    ]
    total_weight = sum(workload.context_counts.values())
    coverage_weight = sum(workload.context_counts[c] for c in selected)
    coverage = coverage_weight / total_weight if total_weight else None
    rejection = 1 - coverage if coverage is not None else None

    common = [row for row in rows if row["conditioned_success"] is not None]
    conditioned_successes = sum(int(row["conditioned_success"]) for row in common)
    fixed_successes = sum(int(row["fixed_success"]) for row in rows)
    common_fixed_successes = sum(int(row["fixed_success"]) for row in common)
    conditioned_completion = conditioned_successes / len(common) if common else None
    fixed_completion = fixed_successes / len(rows) if rows else None
    common_fixed_completion = common_fixed_successes / len(common) if common else None
    delta_pp = (
        (conditioned_completion - common_fixed_completion) * 100 if common else None
    )
    ci_low, ci_high = tr.bootstrap_delta(
        rows_by_context,
        selected,
        n,
        q_pct,
        args.bootstrap_resamples,
        args.bootstrap_unit,
        args.base_seed,
    )
    return {
        "n": n,
        "q": q,
        "q_pct": q_pct,
        "heldout_runs_per_context": args.heldout_runs,
        "heldout_contexts": len(tr.CONTEXT_ORDER),
        "selected_contexts": "|".join(selected),
        "rejected_contexts": "|".join(c for c in tr.CONTEXT_ORDER if c not in selected),
        "decision_coverage": coverage,
        "decision_rejection": rejection,
        "conditioned_successes": conditioned_successes,
        "conditioned_trials": len(common),
        "conditioned_completion": conditioned_completion,
        "fixed_successes": fixed_successes,
        "fixed_trials": len(rows),
        "fixed_completion": fixed_completion,
        "common_conditioned_successes": conditioned_successes,
        "common_fixed_successes": common_fixed_successes,
        "common_trials": len(common),
        "common_conditioned_completion": conditioned_completion,
        "common_fixed_completion": common_fixed_completion,
        "delta_percentage_points": delta_pp,
        "bootstrap_ci_low_percentage_points": ci_low,
        "bootstrap_ci_high_percentage_points": ci_high,
        "bootstrap_resamples": args.bootstrap_resamples,
        "response_slot_policy": args.response_slot_policy,
        "bootstrap_unit": args.bootstrap_unit,
    }


def run(args: argparse.Namespace) -> dict[str, object]:
    started = time.perf_counter()
    workload, manifest = tr.load_checked_workload(args.data_path, args.manifest_path)
    data_sha = manifest["local_file"]["sha256"]
    policy = args.response_slot_policy

    calibration_records: list[dict[str, object]] = []
    decisions: dict[tuple[int, int], dict[str, dict[str, object]]] = {}
    for n in tr.COMMITTEE_SIZES:
        for q in tr.RESPONSE_PROBABILITIES:
            q_pct = int(round(q * 100))
            counts = tr.calibration_counts(
                n, q, args.base_seed, args.calibration_runs, policy
            )
            calibration_records.append(
                {
                    "n": n,
                    "q": q,
                    "q_pct": q_pct,
                    "seed": tr.calibration_seed(n, q_pct, args.base_seed),
                    "runs": args.calibration_runs,
                    "response_count_frequency": dict(sorted(Counter(counts).items())),
                    "counts": counts,
                }
            )
            decisions[(n, q_pct)] = {
                c: tr.decision_for_context(c, n, q, counts) for c in tr.CONTEXT_ORDER
            }

    analysis_cells: list[dict[str, object]] = []
    summaries: list[dict[str, object]] = []
    for n in tr.COMMITTEE_SIZES:
        for q in tr.RESPONSE_PROBABILITIES:
            q_pct = int(round(q * 100))
            rows, rows_by_context = heldout_cell(
                n,
                q,
                q_pct,
                decisions[(n, q_pct)],
                workload,
                args.heldout_runs,
                policy,
                args.base_seed,
            )
            analysis_cells.extend(rows)
            summaries.append(
                summarize_cell(
                    n,
                    q,
                    q_pct,
                    rows,
                    rows_by_context,
                    decisions[(n, q_pct)],
                    workload,
                    args,
                )
            )

    keys = [
        (n, q, int(round(q * 100)))
        for n in tr.COMMITTEE_SIZES
        for q in tr.RESPONSE_PROBABILITIES
    ]
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    tr.write_json(out / "calibration_records.json", calibration_records)
    tr.write_json(
        out / "decision_records.json",
        [
            {"n": n, "q": q, "q_pct": q_pct, "contexts": decisions[(n, q_pct)]}
            for n, q, q_pct in keys
        ],
    )
    tr.write_csv(
        out / "decision_records.csv",
        [
            {
                "n": n,
                "q": q,
                "q_pct": q_pct,
                "policy_version": tr.POLICY_VERSION,
                **{
                    f"{c}_decision": decisions[(n, q_pct)][c]["decision"]
                    for c in tr.CONTEXT_ORDER
                },
                **{
                    f"{c}_selected_threshold": decisions[(n, q_pct)][c][
                        "selected_threshold"
                    ]
                    for c in tr.CONTEXT_ORDER
                },
                **{
                    f"{c}_rejection_reason": decisions[(n, q_pct)][c][
                        "rejection_reason"
                    ]
                    for c in tr.CONTEXT_ORDER
                },
            }
            for n, q, q_pct in keys
        ],
    )
    tr.write_csv(out / "analysis_cells.csv", analysis_cells)
    tr.write_csv(out / "summary.csv", summaries)

    record = {
        "record_type": "primary_run",
        "scope": {
            "primary_outcome": "deadline_bounded_reconstruction_completion",
            "comparison": "conditioned_selector_vs_fixed_threshold_5",
            "logical_response_schedule": {
                "slots": tr.RESPONSE_SLOTS,
                "response_slot_policy": policy,
                "custodian_response_rule": (
                    "count_once_if_valid_in_any_slot"
                    if policy == "union_once"
                    else policy
                ),
                "q_values": list(tr.RESPONSE_PROBABILITIES),
            },
            "reconstruction_check": {
                "scheme": "standard Shamir sharing over a fixed prime field",
                "field_prime": tr.FIELD_PRIME,
                "purpose": "local correctness check for matched completion trials",
                "not_established": [
                    "distributed protocol security",
                    "production availability",
                    "threshold conversion",
                    "joint-view confidentiality",
                ],
            },
            "interpretation": (
                "controlled workload and response-condition comparison; not a "
                "production availability or security-label estimate"
            ),
        },
        "data": {
            "path": tr.repo_relative(args.data_path),
            "manifest_path": tr.repo_relative(args.manifest_path),
            "sha256": data_sha,
            "date_start_inclusive": tr.DATE_START,
            "date_end_inclusive": tr.DATE_END,
            "native_observation_unit": "one released purchase-history row",
            "parent_order_reconstruction": False,
            "basket_aggregation": False,
        },
        "specification": {
            "committee_sizes": list(tr.COMMITTEE_SIZES),
            "candidate_thresholds": "2..n",
            "fixed_threshold": tr.FIXED_THRESHOLD,
            "calibration_fraction_by_respondent": tr.CALIBRATION_FRACTION,
            "calibration_runs_per_n_q": args.calibration_runs,
            "heldout_runs_per_context_n_q": args.heldout_runs,
            "bootstrap_resamples": args.bootstrap_resamples,
            "bootstrap_unit": args.bootstrap_unit,
            "policy_version": tr.POLICY_VERSION,
            "response_slot_policy": policy,
            "family_alpha": tr.FAMILY_ALPHA,
            "base_seed": args.base_seed,
            "seed_policy": "derived from the base seed (threshold_rule.py)",
            "context_policy": tr.CONTEXT_POLICY,
        },
        "workload": {
            "calibration_response_ids": workload.calibration_response_ids,
            "heldout_response_ids": workload.heldout_response_ids,
            "calibration_eligible_rows": workload.stats["calibration_eligible_rows"],
            "heldout_eligible_rows": workload.stats["heldout_eligible_rows"],
            "heldout_context_counts": workload.context_counts,
            "calibration_tertiles": workload.tertiles,
            "exclusion_and_missingness_counts": workload.stats,
        },
        "artifacts": {
            "output_dir": tr.repo_relative(out),
            "files": {name: tr.sha256_file(out / name) for name in OUTPUT_FILES},
            "module_sha256": tr.sha256_file(Path(tr.__file__)),
            "script_sha256": tr.sha256_file(Path(__file__)),
        },
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "command": " ".join(sys.argv),
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "elapsed_seconds": time.perf_counter() - started,
        },
    }
    tr.write_json(out / "run_record.json", record)
    return record


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-seed", type=int, default=tr.BASE_SEED)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--data-path", type=Path, default=tr.DATA_PATH)
    parser.add_argument("--manifest-path", type=Path, default=tr.MANIFEST_PATH)
    parser.add_argument(
        "--calibration-runs",
        type=int,
        default=tr.CALIBRATION_RUNS,
        help="calibration runs per (n, q) (default: %(default)s)",
    )
    parser.add_argument(
        "--heldout-runs",
        type=int,
        default=tr.HELDOUT_RUNS,
        help="held-out run blocks per context cell (default: %(default)s)",
    )
    parser.add_argument(
        "--bootstrap-resamples",
        type=int,
        default=tr.BOOTSTRAP_RESAMPLES,
        help="bootstrap resamples (default: %(default)s)",
    )
    parser.add_argument(
        "--response-slot-policy",
        choices=tr.RESPONSE_SLOT_POLICIES,
        default="union_once",
        help="how responses in the slots are counted",
    )
    parser.add_argument(
        "--bootstrap-unit",
        choices=tr.BOOTSTRAP_UNITS,
        default="run_block_within_context",
        help="bootstrap resampling unit",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    record = run(args)
    print(
        json.dumps(
            {
                "output_dir": record["artifacts"]["output_dir"],
                "elapsed_seconds": round(record["environment"]["elapsed_seconds"], 1),
            }
        )
    )


if __name__ == "__main__":
    main()
