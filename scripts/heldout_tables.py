#!/usr/bin/env python3
"""Summarize the 1,000-block held-out trials (Tables 2 and 4, Figure 1).

Reads trials.csv and decisions.csv from --trials-dir and writes there:

context_cells.csv
    Per (n, q, group): selected threshold, completions out of 1,000 with a
    95% Wilson interval for the rule and each fixed threshold, and the matched
    difference (rule minus fixed) with a 95% Newcombe paired interval.
pooled_nq.csv
    Per (n, q): mean completion over the selected groups and the matched
    difference with a 95% percentile bootstrap that resamples run blocks
    within each group (NumPy PCG64 seeded with tr.bootstrap_seed).
summary.json
    Counts of selected cells meeting p_min and of fixed thresholds below t_min.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

import threshold_rule as tr

RESAMPLES = 2000


def context_row(n, q_pct, context, decision, rows):
    trials = len(rows)
    out = {
        "n": n,
        "q_pct": q_pct,
        "context": context,
        "t_min": int(decision["minimum_threshold"]),
        "p_min": float(decision["p_min"]),
        "decision": decision["decision"],
        "selected_threshold": decision["selected_threshold"],
        "trials": trials,
    }
    rule = (
        None
        if decision["selected_threshold"] == ""
        else [int(r["selector_success"]) for r in rows]
    )
    if rule is not None:
        s = sum(rule)
        lo, hi = tr.wilson_interval(s, trials)
        out.update(
            rule_successes=s,
            rule_rate=s / trials,
            rule_wilson_low=lo,
            rule_wilson_high=hi,
            rule_meets_p_min_point=s / trials >= out["p_min"],
            rule_wilson_low_ge_p_min=lo >= out["p_min"],
        )
    else:
        out.update(
            rule_successes="",
            rule_rate="",
            rule_wilson_low="",
            rule_wilson_high="",
            rule_meets_p_min_point="",
            rule_wilson_low_ge_p_min="",
        )
    for name in tr.FIXED_BASELINES:
        fixed = [int(r[f"{name}_success"]) for r in rows]
        s = sum(fixed)
        lo, hi = tr.wilson_interval(s, trials)
        t = tr.fixed_threshold(name, n)
        out[f"{name}_threshold"] = t
        out[f"{name}_meets_t_min"] = t >= out["t_min"]
        out[f"{name}_successes"] = s
        out[f"{name}_rate"] = s / trials
        out[f"{name}_wilson_low"] = lo
        out[f"{name}_wilson_high"] = hi
        if rule is not None:
            both = sum(x == 1 and y == 1 for x, y in zip(rule, fixed))
            rule_only = sum(x == 1 and y == 0 for x, y in zip(rule, fixed))
            fixed_only = sum(x == 0 and y == 1 for x, y in zip(rule, fixed))
            neither = trials - both - rule_only - fixed_only
            low, high = tr.newcombe_paired(both, rule_only, fixed_only, neither)
            out[f"{name}_diff_pp"] = (rule_only - fixed_only) / trials * 100
            out[f"{name}_diff_low_pp"] = low * 100
            out[f"{name}_diff_high_pp"] = high * 100
            out[f"{name}_discordant_rule_only"] = rule_only
            out[f"{name}_discordant_fixed_only"] = fixed_only
        else:
            for key in (
                "diff_pp",
                "diff_low_pp",
                "diff_high_pp",
                "discordant_rule_only",
                "discordant_fixed_only",
            ):
                out[f"{name}_{key}"] = ""
    return out


def pooled_row(n, q_pct, groups, decisions, base_seed, resamples):
    selected = [
        c
        for c in tr.CONTEXT_ORDER
        if decisions[(n, q_pct, c)]["selected_threshold"] != ""
    ]
    out = {
        "n": n,
        "q_pct": q_pct,
        "selected_groups": "|".join(selected),
        "common_trials": 1000 * len(selected),
    }
    rng = np.random.default_rng(tr.bootstrap_seed(n, q_pct, base_seed))
    outcomes = {}
    for c in selected:
        rows = groups[(n, q_pct, c)]
        outcomes[c] = {"rule": np.array([int(r["selector_success"]) for r in rows])}
        for name in tr.FIXED_BASELINES:
            outcomes[c][name] = np.array([int(r[f"{name}_success"]) for r in rows])
    rule_mean = np.mean([outcomes[c]["rule"].mean() for c in selected])
    out["rule_completion"] = float(rule_mean)
    index = {c: rng.integers(0, 1000, size=(resamples, 1000)) for c in selected}
    for name in tr.FIXED_BASELINES:
        fixed_mean = np.mean([outcomes[c][name].mean() for c in selected])
        boots = (
            np.mean(
                [
                    outcomes[c]["rule"][index[c]].mean(axis=1)
                    - outcomes[c][name][index[c]].mean(axis=1)
                    for c in selected
                ],
                axis=0,
            )
            * 100
        )
        out[f"{name}_completion_common"] = float(fixed_mean)
        out[f"{name}_diff_pp"] = float((rule_mean - fixed_mean) * 100)
        out[f"{name}_boot_low_pp"] = float(np.percentile(boots, 2.5))
        out[f"{name}_boot_high_pp"] = float(np.percentile(boots, 97.5))
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--trials-dir",
        type=Path,
        required=True,
        help="output folder of heldout_trials.py",
    )
    parser.add_argument("--base-seed", type=int, default=tr.BASE_SEED)
    parser.add_argument(
        "--resamples",
        type=int,
        default=RESAMPLES,
        help="bootstrap resamples (default: %(default)s)",
    )
    args = parser.parse_args()

    trials = tr.read_csv(args.trials_dir / "trials.csv")
    decisions = {
        (int(r["n"]), int(r["q_pct"]), r["context"]): r
        for r in tr.read_csv(args.trials_dir / "decisions.csv")
    }
    groups: dict[tuple[int, int, str], list[dict[str, str]]] = {}
    for t in trials:
        groups.setdefault((int(t["n"]), int(t["q_pct"]), t["context"]), []).append(t)

    cell_rows = [
        context_row(n, q_pct, c, decisions[(n, q_pct, c)], rows)
        for (n, q_pct, c), rows in groups.items()
    ]
    pooled = [
        pooled_row(n, q_pct, groups, decisions, args.base_seed, args.resamples)
        for n in sorted({k[0] for k in groups})
        for q_pct in sorted({k[1] for k in groups})
    ]
    tr.write_csv(args.trials_dir / "context_cells.csv", cell_rows)
    tr.write_csv(args.trials_dir / "pooled_nq.csv", pooled)

    selected = [r for r in cell_rows if r["decision"] == "select"]
    summary = {
        "selected_cells": len(selected),
        "rejected_cells": len(cell_rows) - len(selected),
        "rule_point_rate_ge_p_min": sum(
            bool(r["rule_meets_p_min_point"]) for r in selected
        ),
        "rule_wilson_low_ge_p_min": sum(
            bool(r["rule_wilson_low_ge_p_min"]) for r in selected
        ),
        "fixed_below_t_min_cells": {
            f: sum(not r[f"{f}_meets_t_min"] for r in cell_rows)
            for f in tr.FIXED_BASELINES
        },
        "numpy": np.__version__,
    }
    (args.trials_dir / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
