#!/usr/bin/env python3
"""Summarize the twelve further seeds against the exact probability (Section 6).

For each seed, reads context_cells.csv and counts selected cells, rejections,
unnecessary rejections, thresholds below the best admissible value, agreement
with the exact oracle, exact violations of t_min or p_min, held-out Wilson
lower bounds at or above p_min, and decisions that differ from the primary
seed. Standard library only.
"""

import argparse
import csv
import math
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
P_MIN = {"low": 0.80, "middle": 0.90, "high": 0.95}


def t_min(group, n):
    return {
        "low": 2,
        "middle": math.ceil(0.6 * n - 1e-9),
        "high": math.ceil(0.8 * n - 1e-9),
    }[group]


def exact(n, q_pct, t):
    r = 1 - (1 - q_pct / 100) ** 3
    return sum(comb(n, k) * r**k * (1 - r) ** (n - k) for k in range(t, n + 1))


def read_cells(folder):
    with open(Path(folder) / "context_cells.csv", newline="") as f:
        return list(csv.DictReader(f))


def summarise(seed, cells, primary):
    selected = [r for r in cells if r["selected_threshold"]]
    out = dict(
        unnecessary_rejections=0,
        below_best=0,
        oracle_agree=0,
        exact_violations=0,
        heldout_wilson_low_ge_pmin=0,
        decisions_changed_vs_primary=0,
    )
    min_p = 1.0
    for r in cells:
        n, q, g = int(r["n"]), int(r["q_pct"]), r["context"]
        admissible = [
            t for t in range(t_min(g, n), n + 1) if exact(n, q, t) >= P_MIN[g]
        ]
        best = max(admissible) if admissible else None
        t = int(r["selected_threshold"]) if r["selected_threshold"] else None
        if t == best:
            out["oracle_agree"] += 1
        if t != primary[(n, q, g)]:
            out["decisions_changed_vs_primary"] += 1
        if t is None:
            if best is not None:
                out["unnecessary_rejections"] += 1
            continue
        p = exact(n, q, t)
        min_p = min(min_p, p)
        if t < t_min(g, n) or p < P_MIN[g]:
            out["exact_violations"] += 1
        if best is not None and t < best:
            out["below_best"] += 1
        if float(r["rule_wilson_low"]) >= P_MIN[g]:
            out["heldout_wilson_low_ge_pmin"] += 1
    row = dict(seed=seed, selected=len(selected), rejected=len(cells) - len(selected))
    row.update(out)
    row["heldout_wilson_low_ge_pmin"] = (
        f"{out['heldout_wilson_low_ge_pmin']}/{len(selected)}"
    )
    row["min_exact_p_selected"] = round(min_p, 3)
    return row


def summary_rows(primary_dir, seeds_dir, seeds):
    primary_cells = read_cells(primary_dir)
    primary = {
        (int(r["n"]), int(r["q_pct"]), r["context"]): (
            int(r["selected_threshold"]) if r["selected_threshold"] else None
        )
        for r in primary_cells
    }
    rows = [summarise("20260928 (primary)", primary_cells, primary)]
    for s in seeds:
        rows.append(summarise(s, read_cells(Path(seeds_dir) / f"seed{s}"), primary))
    return rows


def read_seeds(path):
    return [s.strip() for s in Path(path).read_text().split() if s.strip()]


def write_rows(path, rows):
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--primary",
        default=ROOT / "results/heldout/seed20260928",
        help="folder with the primary seed's context_cells.csv",
    )
    parser.add_argument(
        "--seeds-dir",
        default=ROOT / "results_seeds",
        help="folder with one seed<N>/ subfolder per seed",
    )
    parser.add_argument(
        "--seeds",
        default=ROOT / "results_seeds/seeds.txt",
        help="text file with one seed per line",
    )
    parser.add_argument("--output", required=True, help="CSV file to write")
    args = parser.parse_args()

    seeds = read_seeds(args.seeds)
    rows = summary_rows(args.primary, args.seeds_dir, seeds)
    write_rows(args.output, rows)
    further = rows[1:]
    selected = sum(r["selected"] for r in further)
    violations = sum(r["exact_violations"] for r in further)
    below = 0
    for r in further:
        met, total = r["heldout_wilson_low_ge_pmin"].split("/")
        below += int(total) - int(met)
    print(
        f"{len(seeds)} seeds: {selected} selected thresholds, {violations} exact "
        f"violations, {below} held-out Wilson lower bounds below p_min"
    )


if __name__ == "__main__":
    main()
