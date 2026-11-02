#!/usr/bin/env python3
"""Compare the rule with a context-free threshold calibrated in the same way.

CF-high gives every request of a condition (n, q) the high group's decision
and rejects every request when the high group is rejected. Because t_min and
p_min do not decrease from the low to the high group, the feasible sets are
nested, so CF-high is the largest threshold that meets all three groups'
requirements (checked below). For each seed the script reports coverage, the
threshold gain of the low and middle groups and its exact availability cost;
for the two main seeds also the matched held-out completion difference; and
a sweep of the spread between the groups' policies, re-deciding from the
calibration counts of the same seeded streams. No new random draws. Standard
library only. Criteria: docs/preregistered_expectations.md.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from fractions import Fraction
from pathlib import Path

import threshold_rule as tr

PRIMARY_SEED = 20260928
SECOND_SEED = 20261010
Q_PCTS = (60, 80, 95)
LAMBDAS = (Fraction(0), Fraction(1, 2), Fraction(1), Fraction(3, 2))
HIGH_P_MIN = Fraction("0.95")
HIGH_FRACTION = Fraction(4, 5)
SERVED_GROUPS = ("low", "middle")
PREREGISTRATION = tr.ROOT / "docs" / "preregistered_expectations.md"


def spread_policy(context: str, n: int, lam: Fraction) -> tuple[int, float]:
    """(t_min, p_min) of a group when the spread between groups is scaled by lam.

    lam = 1 is the paper's policy; lam = 0 gives every group the high policy.
    """
    base_t = {"low": 2, "middle": (3 * n + 4) // 5, "high": (4 * n + 4) // 5}[context]
    base_p = Fraction(str(tr.CONTEXT_POLICY[context]["p_min"]))
    top = HIGH_FRACTION * n
    t_min = max(2, math.ceil(top - lam * (top - base_t)))
    p_min = HIGH_P_MIN - lam * (HIGH_P_MIN - base_p)
    return t_min, float(p_min)


def decide(bounds: dict[int, float], t_min: int, p_min: float) -> int | None:
    feasible = [t for t, lower in bounds.items() if t >= t_min and lower >= p_min]
    return max(feasible) if feasible else None


def candidate_bounds(counts: list[int], n: int) -> dict[int, float]:
    alpha = tr.FAMILY_ALPHA / (n - 1)
    return {
        t: tr.wilson_lower(sum(c >= t for c in counts), len(counts), alpha)
        for t in range(2, n + 1)
    }


def summarise(decisions, weights, n_values=tr.COMMITTEE_SIZES, q_pcts=Q_PCTS):
    """Coverage and threshold gain for one seed.

    decisions[(n, q_pct)][context] is the selected threshold or None.
    """
    total = sum(weights.values())
    cov_rule, cov_cf, cells = [], [], []
    for n in n_values:
        for q in q_pcts:
            d = decisions[(n, q)]
            t_cf = d["high"]
            cov_rule.append(
                sum(weights[c] for c in tr.CONTEXT_ORDER if d[c] is not None) / total
            )
            cov_cf.append(1.0 if t_cf is not None else 0.0)
            for c in tr.CONTEXT_ORDER:
                if d[c] is None:
                    continue
                tr.require(t_cf is None or d[c] >= t_cf, f"dt < 0 at {(n, q, c)}")
                cells.append((n, q, c, d[c], t_cf))
    feasible = [(n, q) for n in n_values for q in q_pcts if decisions[(n, q)]["high"]]
    row = {
        "rule_coverage": sum(cov_rule) / len(cov_rule),
        "cf_high_coverage": sum(cov_cf) / len(cov_cf),
    }
    row["coverage_gain_pp"] = (row["rule_coverage"] - row["cf_high_coverage"]) * 100
    row["conditions_cf_feasible"] = len(feasible)
    row["cells_served_only_by_rule"] = sum(t_cf is None for *_, t_cf in cells)
    for c in SERVED_GROUPS:
        gains = [
            t - t_cf for _, _, cc, t, t_cf in cells if cc == c and t_cf is not None
        ]
        row[f"mean_dt_{c}"] = sum(gains) / len(gains) if gains else ""
        row[f"conditions_dt_pos_{c}"] = sum(g > 0 for g in gains)
    row["cells_dt_negative"] = sum(
        t < t_cf for *_, t, t_cf in cells if t_cf is not None
    )
    return row, cells


def read_decisions(path: Path) -> dict[tuple[int, int], dict[str, int | None]]:
    out: dict[tuple[int, int], dict[str, int | None]] = defaultdict(dict)
    for r in tr.read_csv(path):
        t = r["selected_threshold"]
        out[(int(r["n"]), int(r["q_pct"]))][r["context"]] = int(t) if t else None
    return dict(out)


def seed_folders(results: Path, seeds_dir: Path) -> list[tuple[str, str, Path]]:
    folders = [
        (str(PRIMARY_SEED), "primary", results / "heldout" / f"seed{PRIMARY_SEED}"),
        (str(SECOND_SEED), "second", results / "heldout" / f"seed{SECOND_SEED}"),
    ]
    for seed in (seeds_dir / "seeds.txt").read_text().split():
        folders.append((seed, "further", seeds_dir / f"seed{seed}"))
    return folders


def matched_rows(seed, folder, decisions):
    """Held-out completion, rule minus CF-high, where the two thresholds differ."""
    counts = defaultdict(list)
    rule = defaultdict(int)
    for r in tr.read_csv(folder / "trials.csv"):
        key = (int(r["n"]), int(r["q_pct"]), r["context"])
        counts[key].append(int(r["response_count"]))
        rule[key] += int(r["selector_success"] or 0)
    rows = []
    for (n, q), d in sorted(decisions.items()):
        t_cf = d["high"]
        for c in SERVED_GROUPS:
            t = d[c]
            if t_cf is None or t == t_cf:
                continue
            values = counts[(n, q, c)]
            rule_s = sum(v >= t for v in values)
            cf_s = sum(v >= t_cf for v in values)
            tr.require(rule_s == rule[(n, q, c)], f"rule outcome at {(n, q, c)}")
            trials = len(values)
            low, high = tr.newcombe_paired(rule_s, 0, cf_s - rule_s, trials - cf_s)
            rows.append(
                {
                    "seed": seed,
                    "n": n,
                    "q_pct": q,
                    "context": c,
                    "rule_t": t,
                    "cf_t": t_cf,
                    "trials": trials,
                    "rule_successes": rule_s,
                    "cf_successes": cf_s,
                    "diff_pp": (rule_s - cf_s) / trials * 100,
                    "newcombe_low_pp": 100 * low,
                    "newcombe_high_pp": 100 * high,
                    "p_min": tr.CONTEXT_POLICY[c]["p_min"],
                }
            )
    return rows


def run(results: Path, seeds_dir: Path, out: Path) -> None:
    record = results / "heldout" / f"seed{PRIMARY_SEED}" / "run_record.json"
    weights = json.loads(record.read_text())["heldout_context_counts"]
    by_seed, cell_rows, matched, spread = [], [], [], []
    stored_match = 0
    for seed, role, folder in seed_folders(results, seeds_dir):
        decisions = read_decisions(folder / "decisions.csv")
        row, cells = summarise(decisions, weights)
        costs = defaultdict(list)
        for n, q, c, t, t_cf in cells:
            p_rule = tr.exact_completion(n, t, q / 100)
            p_cf = "" if t_cf is None else tr.exact_completion(n, t_cf, q / 100)
            cost = "" if t_cf is None else p_cf - p_rule
            if c in SERVED_GROUPS and t_cf is not None:
                costs[c].append(cost)
            cell_rows.append(
                {
                    "seed": seed,
                    "n": n,
                    "q_pct": q,
                    "context": c,
                    "rule_t": t,
                    "cf_t": "" if t_cf is None else t_cf,
                    "dt": "" if t_cf is None else t - t_cf,
                    "p_rule": p_rule,
                    "p_cf": p_cf,
                    "exact_cost": cost,
                }
            )
        for c in SERVED_GROUPS:
            row[f"mean_exact_cost_{c}"] = (
                sum(costs[c]) / len(costs[c]) if costs[c] else ""
            )
        row["max_exact_cost"] = max(costs["low"] + costs["middle"], default="")
        by_seed.append({"seed": seed, "role": role, **row})
        if role != "further":
            matched += matched_rows(seed, folder, decisions)

        base_seed = int(seed)
        for n in tr.COMMITTEE_SIZES:
            for q in Q_PCTS:
                bounds = candidate_bounds(
                    tr.calibration_counts(n, q / 100, base_seed), n
                )
                for lam in LAMBDAS:
                    policy = {c: spread_policy(c, n, lam) for c in tr.CONTEXT_ORDER}
                    chosen = {c: decide(bounds, *policy[c]) for c in tr.CONTEXT_ORDER}
                    joint = [
                        t
                        for t in bounds
                        if all(
                            t >= policy[c][0] and bounds[t] >= policy[c][1]
                            for c in tr.CONTEXT_ORDER
                        )
                    ]
                    tr.require(
                        chosen["high"] == (max(joint) if joint else None),
                        f"CF-high is not the joint maximum at {(seed, n, q, lam)}",
                    )
                    if lam == 1:
                        tr.require(
                            chosen == decisions[(n, q)],
                            f"seed {seed}: re-derived decisions differ at {(n, q)}",
                        )
                        stored_match += 3
                    spread.append((seed, role, lam, n, q, chosen))

    spread_rows = []
    for seed, role, _ in seed_folders(results, seeds_dir):
        for lam in LAMBDAS:
            decisions = {
                (n, q): chosen
                for s, _, lm, n, q, chosen in spread
                if s == seed and lm == lam
            }
            row, _ = summarise(decisions, weights)
            rejections = sum(t is None for d in decisions.values() for t in d.values())
            spread_rows.append(
                {
                    "seed": seed,
                    "role": role,
                    "lambda": float(lam),
                    "rule_rejections": rejections,
                    **row,
                }
            )

    thirteen = [r for r in by_seed if r["role"] != "second"]
    zero = [r for r in spread_rows if r["lambda"] == 0]
    cf1 = (
        all(r["cells_dt_negative"] == 0 for r in by_seed + spread_rows)
        and all(
            r["coverage_gain_pp"] == 0
            and r["conditions_dt_pos_low"] == 0
            and r["conditions_dt_pos_middle"] == 0
            for r in zero
        )
        and stored_match == 15 * 3 * len(by_seed)
    )
    criteria = {
        "CF1": {
            "cells_dt_negative": sum(
                r["cells_dt_negative"] for r in by_seed + spread_rows
            ),
            "lambda0_max_abs_gain_pp": max(abs(r["coverage_gain_pp"]) for r in zero),
            "stored_decisions_rederived": stored_match,
            "pass": cf1,
        },
        "thirteen_seeds": {
            key: [min(r[key] for r in thirteen), max(r[key] for r in thirteen)]
            for key in (
                "rule_coverage",
                "cf_high_coverage",
                "coverage_gain_pp",
                "conditions_cf_feasible",
                "conditions_dt_pos_low",
                "conditions_dt_pos_middle",
                "max_exact_cost",
            )
        },
    }
    criteria["thirteen_seeds"]["mean_coverage_gain_pp"] = sum(
        r["coverage_gain_pp"] for r in thirteen
    ) / len(thirteen)
    by_lambda = {}
    for lam in LAMBDAS:
        rows = [r for r in spread_rows if r["lambda"] == lam and r["role"] != "second"]
        by_lambda[f"{float(lam):g}"] = {
            "coverage_gain_pp_min": min(r["coverage_gain_pp"] for r in rows),
            "coverage_gain_pp_max": max(r["coverage_gain_pp"] for r in rows),
            "coverage_gain_pp_mean": sum(r["coverage_gain_pp"] for r in rows)
            / len(rows),
            "conditions_dt_pos_low_range": [
                min(r["conditions_dt_pos_low"] for r in rows),
                max(r["conditions_dt_pos_low"] for r in rows),
            ],
            "conditions_dt_pos_middle_range": [
                min(r["conditions_dt_pos_middle"] for r in rows),
                max(r["conditions_dt_pos_middle"] for r in rows),
            ],
        }
    criteria["policy_spread_thirteen_seeds"] = by_lambda

    out.mkdir(parents=True, exist_ok=True)
    tr.write_csv(out / "by_seed.csv", by_seed)
    tr.write_csv(out / "cells.csv", cell_rows)
    tr.write_csv(out / "matched_completion.csv", matched)
    tr.write_csv(out / "policy_spread.csv", spread_rows)
    tr.write_json(out / "criteria.json", criteria)
    tr.write_json(
        out / "run_record.json",
        {
            "module_sha256": tr.sha256_file(Path(tr.__file__)),
            "script_sha256": tr.sha256_file(Path(__file__)),
            "preregistration_sha256": tr.sha256_file(PREREGISTRATION),
            "context_weights": weights,
            "lambdas": [float(lam) for lam in LAMBDAS],
            "seeds": [r["seed"] for r in by_seed],
        },
    )
    write_markdown(out / "summary.md", by_seed, matched, by_lambda)
    print("CF1", "PASS" if cf1 else "NOT MET")


def write_markdown(path, by_seed, matched, by_lambda):
    lines = [
        "# Rule against the context-free baseline CF-high",
        "",
        "Coverage: mean over the 15 conditions, weighted by held-out records per "
        "group. dt: rule threshold minus CF-high threshold, in the conditions "
        "where CF-high is feasible.",
        "",
        "| Seed | Rule coverage | CF-high coverage | Gain (pp) | CF-high feasible "
        "| Low dt > 0 | Middle dt > 0 | Mean exact cost (low, middle) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in by_seed:
        lines.append(
            f"| {r['seed']} ({r['role']}) | {r['rule_coverage']:.4f} "
            f"| {r['cf_high_coverage']:.4f} | {r['coverage_gain_pp']:.2f} "
            f"| {r['conditions_cf_feasible']} | {r['conditions_dt_pos_low']} "
            f"| {r['conditions_dt_pos_middle']} "
            f"| {r['mean_exact_cost_low']:.4f}, {r['mean_exact_cost_middle']:.4f} |"
        )
    lines += [
        "",
        "Matched held-out completion where the thresholds differ (rule minus "
        "CF-high, percentage points, Newcombe 95% interval):",
        "",
        "| Seed | n | q (%) | Group | Rule t | CF t | Rule (%) | Diff [95% CI] |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in matched:
        lines.append(
            f"| {r['seed']} | {r['n']} | {r['q_pct']} | {r['context']} "
            f"| {r['rule_t']} | {r['cf_t']} | {r['rule_successes'] / 10:.1f} "
            f"| {r['diff_pp']:.1f} [{r['newcombe_low_pp']:.1f}, "
            f"{r['newcombe_high_pp']:.1f}] |"
        )
    lines += [
        "",
        "Policy spread (thirteen seeds; lambda = 1 is the paper's policy):",
        "",
        "| lambda | Coverage gain, pp (min, mean, max) | Low dt > 0 | Middle dt > 0 |",
        "|---|---|---|---|",
    ]
    for lam, s in by_lambda.items():
        low, mid = s["conditions_dt_pos_low_range"], s["conditions_dt_pos_middle_range"]
        lines.append(
            f"| {lam} | {s['coverage_gain_pp_min']:.2f}, "
            f"{s['coverage_gain_pp_mean']:.2f}, {s['coverage_gain_pp_max']:.2f} "
            f"| {low[0]}-{low[1]} | {mid[0]}-{mid[1]} |"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=tr.ROOT / "results",
        help="folder with heldout/seed*/ of the two main seeds",
    )
    parser.add_argument(
        "--seeds-dir",
        type=Path,
        default=tr.ROOT / "results_seeds",
        help="folder with seeds.txt and seed<N>/decisions.csv",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.results_dir, args.seeds_dir, args.output_dir)


if __name__ == "__main__":
    main()
