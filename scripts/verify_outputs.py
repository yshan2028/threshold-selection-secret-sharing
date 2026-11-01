#!/usr/bin/env python3
"""Recompute the paper's key numbers from a results folder, without rerunning.

Standard library only. Checks, for both main seeds:
- per-cell completion counts, rates, Wilson intervals, discordant pairs and
  Newcombe paired intervals (Tables 2 and 4) from the 45,000 held-out trials;
- the exact oracle and exact probabilities in the sensitivity rows (Table S1);
- that each run_record.json names the SHA-256 of the current scripts.
It also recomputes Table 3 (exact_check.txt) and, if the folder exists, the
twelve-seed summary. Prints PASS and exits 0 only if every check holds.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import exact_check
import summarize_seeds
import threshold_rule as tr

SEEDS = (20260928, 20261010)
SCRIPTS = {
    "primary": "primary_run.py",
    "fixed_baselines": "fixed_baselines.py",
    "heldout": "heldout_trials.py",
    "sensitivity": "sensitivity.py",
}
# Newcombe (1998), Table III: (a, b, c, d, lower, upper), method 10, rounded.
NEWCOMBE_EXAMPLES = [
    (36, 12, 2, 0, 0.0569, 0.3404),
    (20, 12, 2, 16, 0.0562, 0.3292),
    (18, 12, 2, 18, 0.0562, 0.3290),
    (35, 14, 0, 1, 0.1461, 0.4175),
    (1, 98, 0, 1, 0.9171, 0.9916),
    (30, 0, 0, 24, -0.0358, 0.0358),
]


class CheckError(Exception):
    pass


def check(condition, message):
    if not condition:
        raise CheckError(message)


def close(a, b, what):
    check(
        math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-11),
        f"{what}: {a} != {b}",
    )


def exact_tail(n, t, r):
    return math.fsum(
        math.comb(n, k) * r**k * (1 - r) ** (n - k) for k in range(t, n + 1)
    )


def check_newcombe():
    for a, b, c, d, lo, hi in NEWCOMBE_EXAMPLES:
        got = tr.newcombe_paired(a, b, c, d)
        check(
            max(abs(got[0] - lo), abs(got[1] - hi)) < 0.000051,
            f"Newcombe example {(a, b, c, d)} gives {got}",
        )


def check_heldout(folder: Path) -> int:
    """Recompute context_cells.csv from trials.csv; return the selected count."""
    trials = tr.read_csv(folder / "trials.csv")
    groups = defaultdict(list)
    for r in trials:
        groups[(r["n"], r["q_pct"], r["context"])].append(r)
    check(len(trials) == 45000 and len(groups) == 45, f"{folder}: trial grid")
    selected = 0
    for c in tr.read_csv(folder / "context_cells.csv"):
        n = int(c["n"])
        where = f"{folder.name} n={n} q={c['q_pct']} {c['context']}"
        rows = groups[(c["n"], c["q_pct"], c["context"])]
        check(len(rows) == 1000, f"{where}: trial count")
        methods = [(name, tr.fixed_threshold(name, n)) for name in tr.FIXED_BASELINES]
        if c["selected_threshold"]:
            methods.append(("rule", int(c["selected_threshold"])))
            selected += 1
        for method, t in methods:
            column = "selector_success" if method == "rule" else f"{method}_success"
            for r in rows:
                check(
                    int(r[column]) == int(int(r["response_count"]) >= t),
                    f"{where}: {method} outcome",
                )
            successes = sum(int(r[column]) for r in rows)
            check(
                successes == int(c[f"{method}_successes"]), f"{where}: {method} count"
            )
            close(successes / 1000, c[f"{method}_rate"], f"{where}: {method} rate")
            lo, hi = tr.wilson_interval(successes, 1000)
            close(lo, c[f"{method}_wilson_low"], f"{where}: {method} Wilson low")
            close(hi, c[f"{method}_wilson_high"], f"{where}: {method} Wilson high")
        if not c["selected_threshold"]:
            continue
        for method in tr.FIXED_BASELINES:
            pairs = [
                (int(r["selector_success"]), int(r[f"{method}_success"])) for r in rows
            ]
            both = sum(x == y == 1 for x, y in pairs)
            rule_only = sum(x == 1 and y == 0 for x, y in pairs)
            fixed_only = sum(x == 0 and y == 1 for x, y in pairs)
            neither = 1000 - both - rule_only - fixed_only
            check(
                rule_only == int(c[f"{method}_discordant_rule_only"])
                and fixed_only == int(c[f"{method}_discordant_fixed_only"]),
                f"{where}: {method} discordant pairs",
            )
            close(
                (rule_only - fixed_only) / 10, c[f"{method}_diff_pp"], f"{where}: diff"
            )
            lo, hi = tr.newcombe_paired(both, rule_only, fixed_only, neither)
            close(100 * lo, c[f"{method}_diff_low_pp"], f"{where}: Newcombe low")
            close(100 * hi, c[f"{method}_diff_high_pp"], f"{where}: Newcombe high")
    return selected


def check_sensitivity(folder: Path) -> int:
    rows = tr.read_csv(folder / "sensitivity_decisions_long.csv")
    check(len(rows) == 945, f"{folder}: expected 945 sensitivity rows")
    for row in rows:
        n = int(row["n"])
        r = 1 - (1 - float(row["q"])) ** int(row["slots"])
        p_min = float(row["p_min"])
        feasible = [
            t
            for t in range(int(row["t_min"]), n + 1)
            if exact_tail(n, t, r) >= p_min - 1e-12
        ]
        where = f"{folder.name} {row['factor']} {row['level']} n={n} q={row['q']}"
        check(
            row["exact_oracle_threshold"] == (str(max(feasible)) if feasible else ""),
            f"{where}: exact oracle",
        )
        if row["selected_threshold"]:
            t = int(row["selected_threshold"])
            check(t >= int(row["t_min"]) and t in feasible, f"{where}: requirement")
            close(exact_tail(n, t, r), row["exact_p_selected"], f"{where}: exact P")
    return len(rows)


def check_provenance(results: Path):
    module_sha = tr.sha256_file(Path(tr.__file__))
    for step, script in SCRIPTS.items():
        script_sha = tr.sha256_file(Path(__file__).with_name(script))
        for record_path in sorted((results / step).glob("seed*/run_record.json")):
            record = json.loads(record_path.read_text())
            shas = record.get("artifacts", record)
            check(
                shas["module_sha256"] == module_sha
                and shas["script_sha256"] == script_sha,
                f"{record_path}: produced by a different version of the scripts",
            )


def check_exact(results: Path):
    retained = (results / "exact_check.txt").read_text().splitlines()
    check(
        retained == exact_check.report(), "exact_check.txt differs from a recomputation"
    )


def check_seeds(results: Path, seeds_dir: Path) -> int:
    seeds = summarize_seeds.read_seeds(seeds_dir / "seeds.txt")
    rows = summarize_seeds.summary_rows(
        results / "heldout/seed20260928", seeds_dir, seeds
    )
    retained = tr.read_csv(seeds_dir / "summary.csv")
    recomputed = [{k: str(v) for k, v in row.items()} for row in rows]
    check(
        retained == recomputed, f"{seeds_dir}/summary.csv differs from a recomputation"
    )
    return sum(row["selected"] for row in rows[1:])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=tr.ROOT / "results",
        help="results folder to check (default: results/)",
    )
    parser.add_argument(
        "--seeds-dir",
        type=Path,
        default=tr.ROOT / "results_seeds",
        help="twelve-seed folder; skipped if it does not exist",
    )
    parser.add_argument("--receipt", type=Path, help="also write the report as JSON")
    args = parser.parse_args()
    results = args.results_dir

    report = {"results_dir": tr.repo_relative(results), "seeds": {}}
    try:
        check_newcombe()
        report["newcombe_published_examples"] = len(NEWCOMBE_EXAMPLES)
        for seed in SEEDS:
            selected = check_heldout(results / "heldout" / f"seed{seed}")
            rows = check_sensitivity(results / "sensitivity" / f"seed{seed}")
            report["seeds"][str(seed)] = {
                "selected": selected,
                "rejected": 45 - selected,
                "sensitivity_rows": rows,
            }
            print(
                f"seed {seed}: {selected} selected, {45 - selected} rejected, "
                f"{rows} sensitivity rows checked"
            )
        check_provenance(results)
        check_exact(results)
        print("Table 3 (exact_check.txt) recomputed")
        if args.seeds_dir.is_dir():
            total = check_seeds(results, args.seeds_dir)
            report["twelve_seeds_selected"] = total
            print(f"twelve-seed summary recomputed ({total} selected thresholds)")
    except CheckError as error:
        print(f"FAIL: {error}")
        return 1
    report["status"] = "PASS"
    if args.receipt:
        args.receipt.write_text(json.dumps(report, indent=2) + "\n")
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
