#!/usr/bin/env python3
"""Compare the 30-block primary runs of two base seeds (Section 6, "Second seed").

Writes comparison.csv (one row per n, q) and comparison.json (counts of
conditions whose direction, coverage, selected groups or intervals agree).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import threshold_rule as tr

TOLERANCE = 1e-9


def read_summary(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    output: dict[tuple[str, str], dict[str, str]] = {}
    for row in tr.read_csv(path):
        key = (row["n"], row["q_pct"])
        if key in output:
            raise ValueError(f"Duplicate summary condition: {key}")
        output[key] = row
    if len(output) != 15:
        raise ValueError(f"Expected 15 summary conditions, got {len(output)}")
    return output


def direction(value: float) -> str:
    if value > TOLERANCE:
        return "positive"
    if value < -TOLERANCE:
        return "negative"
    return "zero"


def largest_positive(values: list[tuple[float, str, str]]) -> dict | None:
    best = max((v for v in values if v[0] > 0), default=None)
    if best is None:
        return None
    return {"delta_percentage_points": best[0], "n": best[1], "q_pct": best[2]}


def compare(primary_dir: Path, second_dir: Path, output_dir: Path) -> dict[str, Any]:
    primary_record = json.loads((primary_dir / "run_record.json").read_text())
    second_record = json.loads((second_dir / "run_record.json").read_text())
    primary = read_summary(primary_dir / "summary.csv")
    second = read_summary(second_dir / "summary.csv")
    if set(primary) != set(second):
        raise ValueError("The two runs have different condition grids")
    primary_spec = primary_record["specification"]
    second_spec = second_record["specification"]
    for field in ("response_slot_policy", "bootstrap_unit", "policy_version"):
        if primary_spec[field] != second_spec[field]:
            raise ValueError(f"Method field differs between runs: {field}")
    if primary_record["data"]["sha256"] != second_record["data"]["sha256"]:
        raise ValueError("The two runs used different data files")

    rows: list[dict[str, Any]] = []
    for key in sorted(primary, key=lambda k: (int(k[0]), int(k[1]))):
        left, right = primary[key], second[key]
        delta_1 = float(left["delta_percentage_points"])
        delta_2 = float(right["delta_percentage_points"])
        low_1 = float(left["bootstrap_ci_low_percentage_points"])
        high_1 = float(left["bootstrap_ci_high_percentage_points"])
        low_2 = float(right["bootstrap_ci_low_percentage_points"])
        high_2 = float(right["bootstrap_ci_high_percentage_points"])
        rows.append(
            {
                "n": key[0],
                "q_pct": key[1],
                "primary_selected_contexts": left["selected_contexts"],
                "second_selected_contexts": right["selected_contexts"],
                "selected_contexts_changed": (
                    left["selected_contexts"] != right["selected_contexts"]
                ),
                "primary_decision_coverage": left["decision_coverage"],
                "second_decision_coverage": right["decision_coverage"],
                "decision_coverage_difference": (
                    float(right["decision_coverage"]) - float(left["decision_coverage"])
                ),
                "primary_delta_percentage_points": delta_1,
                "second_delta_percentage_points": delta_2,
                "delta_difference_percentage_points": delta_2 - delta_1,
                "primary_ci_low_percentage_points": low_1,
                "primary_ci_high_percentage_points": high_1,
                "second_ci_low_percentage_points": low_2,
                "second_ci_high_percentage_points": high_2,
                "intervals_overlap": max(low_1, low_2) <= min(high_1, high_2),
                "primary_direction": direction(delta_1),
                "second_direction": direction(delta_2),
                "direction_consistent": direction(delta_1) == direction(delta_2),
                "primary_common_trials": left["common_trials"],
                "second_common_trials": right["common_trials"],
            }
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "comparison.csv"
    tr.write_csv(csv_path, rows)
    report = {
        "record_type": "seed_comparison",
        "primary_dir": tr.repo_relative(primary_dir),
        "second_dir": tr.repo_relative(second_dir),
        "primary_base_seed": primary_spec["base_seed"],
        "second_base_seed": second_spec["base_seed"],
        "data_sha256": primary_record["data"]["sha256"],
        "method": {
            field: primary_spec[field]
            for field in ("response_slot_policy", "bootstrap_unit", "policy_version")
        },
        "conditions": len(rows),
        "direction_consistent_conditions": sum(r["direction_consistent"] for r in rows),
        "coverage_changed_conditions": sum(
            abs(r["decision_coverage_difference"]) > 1e-12 for r in rows
        ),
        "selected_contexts_changed_conditions": sum(
            r["selected_contexts_changed"] for r in rows
        ),
        "interval_overlap_conditions": sum(r["intervals_overlap"] for r in rows),
        "largest_positive_primary": largest_positive(
            [(r["primary_delta_percentage_points"], r["n"], r["q_pct"]) for r in rows]
        ),
        "largest_positive_second": largest_positive(
            [(r["second_delta_percentage_points"], r["n"], r["q_pct"]) for r in rows]
        ),
        "source_hashes": {
            "primary_summary_sha256": tr.sha256_file(primary_dir / "summary.csv"),
            "second_summary_sha256": tr.sha256_file(second_dir / "summary.csv"),
            "comparison_csv_sha256": tr.sha256_file(csv_path),
        },
        "interpretation_boundary": [
            "This comparison evaluates one additional deterministic response schedule.",
            "It does not establish stochastic process independence or external "
            "generalisation.",
            "Changed coverage or interval values remain part of the conditional "
            "result boundary.",
        ],
    }
    tr.write_json(output_dir / "comparison.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--primary-dir",
        type=Path,
        required=True,
        help="primary_run.py output for the primary seed",
    )
    parser.add_argument(
        "--second-dir",
        type=Path,
        required=True,
        help="primary_run.py output for the second seed",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.primary_dir, args.second_dir, args.output_dir)
    print(
        "conditions",
        report["conditions"],
        "direction consistent",
        report["direction_consistent_conditions"],
        "selected groups changed",
        report["selected_contexts_changed_conditions"],
    )


if __name__ == "__main__":
    main()
