#!/usr/bin/env python3
"""One-factor-at-a-time sensitivity of the decisions (Table S1, Figure S1).

Repeats the calibration and decision step with one setting changed at a time:
p_min shifted by -0.05 or +0.03 (all groups and each group), q in
{0.50, ..., 0.95}, a deadline of 2-4 response slots, calibration size m in
{250, 500, 1000, 2000} and family alpha in {0.01, 0.05, 0.10}. Every selected
threshold is checked against the exact completion probability.

Writes sensitivity_decisions_long.csv, sensitivity_summary.csv,
p_min_margins.json and run_record.json to --output-dir.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from pathlib import Path

import threshold_rule as tr

PRIMARY = {
    "q_values": (0.60, 0.80, 0.95),
    "slots": 3,
    "m": 1000,
    "alpha": 0.05,
}


def settings():
    """(factor, level, change) for every setting, primary first."""
    out = [("primary", "primary", {})]
    for shift in (-0.05, 0.03):
        label = f"{shift:+.2f}"
        out.append(
            ("p_min_all", label, {"p_shift": {c: shift for c in tr.CONTEXT_ORDER}})
        )
        for c in tr.CONTEXT_ORDER:
            out.append((f"p_min_{c}", label, {"p_shift": {c: shift}}))
    for q in (0.50, 0.60, 0.70, 0.80, 0.90, 0.95):
        out.append(("q", f"{q:.2f}", {"q_values": (q,)}))
    for s in (2, 3, 4):
        out.append(("slots", str(s), {"slots": s}))
    for m in (250, 500, 1000, 2000):
        out.append(("m", str(m), {"m": m}))
    for a in (0.01, 0.05, 0.10):
        out.append(("alpha", f"{a:.2f}", {"alpha": a}))
    return out


def run_setting(base_seed, change):
    q_values = change.get("q_values", PRIMARY["q_values"])
    slots = change.get("slots", PRIMARY["slots"])
    m = change.get("m", PRIMARY["m"])
    alpha = change.get("alpha", PRIMARY["alpha"])
    policy = copy.deepcopy(tr.CONTEXT_POLICY)
    for c, shift in change.get("p_shift", {}).items():
        policy[c]["p_min"] = min(0.99, round(policy[c]["p_min"] + shift, 4))

    rows = []
    for n in tr.COMMITTEE_SIZES:
        for q in q_values:
            counts = tr.calibration_counts(n, q, base_seed, m, slots=slots)
            for c in tr.CONTEXT_ORDER:
                d = tr.decision_for_context(
                    c, n, q, counts, family_alpha=alpha, context_policy=policy
                )
                t_min = d["minimum_threshold"]
                p_min = d["p_min"]
                sel = d["selected_threshold"]
                feasible = [
                    t
                    for t in range(max(2, t_min), n + 1)
                    if tr.exact_completion(n, t, q, slots) >= p_min
                ]
                oracle = max(feasible) if feasible else None
                p_sel = None if sel is None else tr.exact_completion(n, sel, q, slots)
                bounds = {
                    e["threshold"]: e["wilson_lower"]
                    for e in d["candidate_evaluations"]
                }
                next_t = (sel if sel is not None else t_min - 1) + 1
                rows.append(
                    {
                        "n": n,
                        "q": q,
                        "q_pct": int(round(q * 100)),
                        "context": c,
                        "slots": slots,
                        "m": m,
                        "alpha": alpha,
                        "t_min": t_min,
                        "p_min": p_min,
                        "selected_threshold": sel,
                        "rejection_reason": d["rejection_reason"],
                        "wilson_lower_selected": None if sel is None else bounds[sel],
                        "wilson_lower_next": bounds.get(next_t),
                        "exact_p_selected": p_sel,
                        "meets_t_min": None if sel is None else sel >= t_min,
                        "meets_p_min_exact": None if sel is None else p_sel >= p_min,
                        "exact_oracle_threshold": oracle,
                    }
                )
    return rows


def fmt(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    return value


def describe(threshold):
    return "reject" if threshold is None else f"t={threshold}"


def summarize(factor, level, rows, primary):
    changed = comparable = 0
    changes = []
    for r in rows:
        key = (r["n"], r["q_pct"], r["context"])
        if key not in primary:
            continue
        comparable += 1
        if r["selected_threshold"] != primary[key]:
            changed += 1
            changes.append(
                f"n={r['n']} q={r['q']:.2f} {r['context']}: "
                f"{describe(primary[key])} -> {describe(r['selected_threshold'])}"
            )
    sel = [r for r in rows if r["selected_threshold"] is not None]
    return {
        "factor": factor,
        "level": level,
        "cells": len(rows),
        "comparable_cells": comparable,
        "decisions_changed": changed if comparable else "",
        "rejections": sum(r["selected_threshold"] is None for r in rows),
        "selected": len(sel),
        "selected_meet_t_min": sum(bool(r["meets_t_min"]) for r in sel),
        "selected_meet_p_min_exact": sum(bool(r["meets_p_min_exact"]) for r in sel),
        "equal_exact_oracle": sum(
            r["selected_threshold"] == r["exact_oracle_threshold"] for r in rows
        ),
        "below_exact_oracle": sum(
            r["selected_threshold"] is not None
            and r["exact_oracle_threshold"] is not None
            and r["selected_threshold"] < r["exact_oracle_threshold"]
            for r in rows
        ),
        "rejected_but_exact_feasible": sum(
            r["selected_threshold"] is None and r["exact_oracle_threshold"] is not None
            for r in rows
        ),
        "min_exact_p_minus_p_min": min(
            (r["exact_p_selected"] - r["p_min"] for r in sel), default=""
        ),
        "changes": "; ".join(changes),
    }


def cell_label(r):
    return f"n={r['n']} q={r['q']:.2f} {r['context']}"


def p_min_margins(primary_rows):
    """Smallest uniform p_min shifts that would change a primary decision."""
    up, down = [], []
    for r in primary_rows:
        if r["selected_threshold"] is not None:
            up.append((r["wilson_lower_selected"] - r["p_min"], r))
        if r["wilson_lower_next"] is not None:
            down.append((r["p_min"] - r["wilson_lower_next"], r))
    up.sort(key=lambda x: x[0])
    down.sort(key=lambda x: x[0])
    return {
        "smallest_upward_p_min_shift_that_removes_a_selected_threshold": {
            "margin": up[0][0],
            "cell": cell_label(up[0][1]),
            "selected_threshold": up[0][1]["selected_threshold"],
            "wilson_lower_selected": up[0][1]["wilson_lower_selected"],
        },
        "smallest_downward_p_min_shift_that_admits_a_larger_threshold": {
            "margin": down[0][0],
            "cell": cell_label(down[0][1]),
            "selected_threshold": down[0][1]["selected_threshold"],
            "wilson_lower_next": down[0][1]["wilson_lower_next"],
        },
        "five_smallest_upward": [
            {"margin": m, "cell": cell_label(r)} for m, r in up[:5]
        ],
        "five_smallest_downward": [
            {"margin": m, "cell": cell_label(r)} for m, r in down[:5]
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-seed", type=int, default=tr.BASE_SEED)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    started = time.perf_counter()

    primary_rows = run_setting(args.base_seed, {})
    primary = {
        (r["n"], r["q_pct"], r["context"]): r["selected_threshold"]
        for r in primary_rows
    }
    long_rows, summary = [], []
    for factor, level, change in settings():
        rows = (
            primary_rows if factor == "primary" else run_setting(args.base_seed, change)
        )
        summary.append(summarize(factor, level, rows, primary))
        long_rows.extend(
            {"factor": factor, "level": level, **{k: fmt(v) for k, v in r.items()}}
            for r in rows
        )

    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    tr.write_csv(out / "sensitivity_decisions_long.csv", long_rows)
    tr.write_csv(out / "sensitivity_summary.csv", summary)
    (out / "p_min_margins.json").write_text(
        json.dumps(p_min_margins(primary_rows), indent=2) + "\n", encoding="utf-8"
    )
    record = {
        "base_seed": args.base_seed,
        "module_sha256": tr.sha256_file(Path(tr.__file__)),
        "script_sha256": tr.sha256_file(Path(__file__)),
        "python": sys.version,
        "elapsed_seconds": time.perf_counter() - started,
    }
    (out / "run_record.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8"
    )
    print("sensitivity done", args.base_seed)


if __name__ == "__main__":
    main()
