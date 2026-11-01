#!/usr/bin/env python3
"""Write the held-out and sensitivity results of both seeds as Markdown tables."""

import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEEDS = (20260928, 20261010)


def read(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def pct(x, digits=1):
    return f"{float(x) * 100:.{digits}f}"


def completion_table(cells, seed):
    out = [
        f"#### Held-out completions per context cell (seed {seed}), of 1,000, "
        "with 95% Wilson interval (%)\n",
        "| n | q% | group | t_min | p_min | rule t | rule completed [Wilson] "
        "| t=5 completed [Wilson] | ceil(0.6n) t | completed [Wilson] "
        "| ceil(0.8n) t | completed [Wilson] |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]

    def fixed(r, k):
        mark = "" if r[f"{k}_meets_t_min"] == "True" else "†"
        return (
            f"{r[f'{k}_successes']}{mark} "
            f"[{pct(r[f'{k}_wilson_low'])}, {pct(r[f'{k}_wilson_high'])}]"
        )

    for r in cells:
        if r["decision"] != "select":
            rule_t, rule = "reject", "-"
        else:
            rule_t = r["selected_threshold"]
            rule = (
                f"{r['rule_successes']} "
                f"[{pct(r['rule_wilson_low'])}, {pct(r['rule_wilson_high'])}]"
            )
        out.append(
            f"| {r['n']} | {r['q_pct']} | {r['context']} | {r['t_min']} "
            f"| {float(r['p_min']):.2f} | {rule_t} | {rule} | {fixed(r, 't5')} "
            f"| {r['t_ceil06n_threshold']} | {fixed(r, 't_ceil06n')} "
            f"| {r['t_ceil08n_threshold']} | {fixed(r, 't_ceil08n')} |"
        )
    out.append(
        "\n† This fixed threshold is below the group's t_min "
        "(it does not meet the policy minimum).\n"
    )
    return out


def difference_table(cells, seed):
    out = [
        f"#### Matched completion difference per context cell (seed {seed}): "
        "rule minus fixed, percentage points, with 95% Newcombe paired interval\n",
        "| n | q% | group | rule t | vs t=5: diff [interval] (b/c) "
        "| vs ceil(0.6n): diff [interval] (b/c) "
        "| vs ceil(0.8n): diff [interval] (b/c) |",
        "|---|---|---|---|---|---|---|",
    ]

    def diff(r, k):
        return (
            f"{float(r[f'{k}_diff_pp']):+.1f} [{float(r[f'{k}_diff_low_pp']):.2f}, "
            f"{float(r[f'{k}_diff_high_pp']):.2f}] "
            f"({r[f'{k}_discordant_rule_only']}/{r[f'{k}_discordant_fixed_only']})"
        )

    for r in cells:
        if r["decision"] != "select":
            out.append(
                f"| {r['n']} | {r['q_pct']} | {r['context']} | reject | - | - | - |"
            )
            continue
        out.append(
            f"| {r['n']} | {r['q_pct']} | {r['context']} | {r['selected_threshold']} "
            f"| {diff(r, 't5')} | {diff(r, 't_ceil06n')} | {diff(r, 't_ceil08n')} |"
        )
    out.append(
        "\nb/c = trials completed only by the rule / trials completed only by "
        "the fixed threshold (discordant pairs).\n"
    )
    return out


def pooled_table(pooled, seed):
    out = [
        f"#### Matched completion difference by (n, q) (seed {seed}): mean over "
        "selected groups, percentage points, with 95% run-block bootstrap interval\n",
        "| n | q% | selected groups | common trials | rule % | t=5 % (common) "
        "| diff [interval] | ceil(0.6n) % (common) | diff [interval] "
        "| ceil(0.8n) % (common) | diff [interval] |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]

    def diff(r, k):
        return (
            f"{pct(r[f'{k}_completion_common'], 2)} | {float(r[f'{k}_diff_pp']):+.2f} "
            f"[{float(r[f'{k}_boot_low_pp']):.2f}, {float(r[f'{k}_boot_high_pp']):.2f}]"
        )

    for r in pooled:
        groups = ", ".join(r["selected_groups"].split("|"))
        out.append(
            f"| {r['n']} | {r['q_pct']} | {groups} | {r['common_trials']} "
            f"| {pct(r['rule_completion'], 2)} | {diff(r, 't5')} "
            f"| {diff(r, 't_ceil06n')} | {diff(r, 't_ceil08n')} |"
        )
    return out


def heldout_tables(results, seed):
    folder = results / "heldout" / f"seed{seed}"
    cells = read(folder / "context_cells.csv")
    lines = completion_table(cells, seed) + difference_table(cells, seed)
    lines += pooled_table(read(folder / "pooled_nq.csv"), seed)
    return "\n".join(lines) + "\n"


def sensitivity_tables(results, seed):
    folder = results / "sensitivity" / f"seed{seed}"
    summary = read(folder / "sensitivity_summary.csv")
    out = [
        f"#### One-factor-at-a-time sensitivity summary (seed {seed})\n",
        "| factor | level | cells | decisions changed (vs primary) | rejections "
        "| selected | selected, meets t_min | selected, meets exact p_min "
        "| equal to exact best t | below exact best t "
        "| rejected but exactly feasible | min exact P - p_min over selected cells |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in summary:
        changed = r["decisions_changed"] or "n/a (new q level)"
        margin = (
            f"{float(r['min_exact_p_minus_p_min']):.4f}"
            if r["min_exact_p_minus_p_min"]
            else "-"
        )
        out.append(
            f"| {r['factor']} | {r['level']} | {r['cells']} | {changed} "
            f"| {r['rejections']} | {r['selected']} | {r['selected_meet_t_min']} "
            f"| {r['selected_meet_p_min_exact']} | {r['equal_exact_oracle']} "
            f"| {r['below_exact_oracle']} | {r['rejected_but_exact_feasible']} "
            f"| {margin} |"
        )
    out.append(f"\n#### Decisions changed in each setting (seed {seed})\n")
    out += [
        f"- {r['factor']} {r['level']}: {r['changes']}" for r in summary if r["changes"]
    ]

    margins = json.loads((folder / "p_min_margins.json").read_text())
    out.append(
        f"\n#### Exact margin of the primary decisions to a uniform shift of p_min "
        f"(seed {seed})\n"
    )
    out.append("| direction | margin | context cell |\n|---|---|---|")
    for key, label in (
        ("five_smallest_upward", "upward (removes a selected t)"),
        ("five_smallest_downward", "downward (admits a larger t)"),
    ):
        for e in margins[key]:
            out.append(f"| {label} | {e['margin']:.12f} | {e['cell']} |")

    primary = [
        r
        for r in read(folder / "sensitivity_decisions_long.csv")
        if r["factor"] == "primary"
    ]
    out.append(
        f"\n#### Cells where the rule's choice differs from the exact best "
        f"threshold, primary setting (seed {seed})\n"
    )
    out.append(
        "| n | q | group | rule t | exact best t | exact P of rule t | p_min |\n"
        "|---|---|---|---|---|---|---|"
    )
    for r in primary:
        if r["selected_threshold"] != r["exact_oracle_threshold"]:
            p = f"{float(r['exact_p_selected']):.4f}" if r["exact_p_selected"] else "-"
            out.append(
                f"| {r['n']} | {r['q']} | {r['context']} "
                f"| {r['selected_threshold'] or 'reject'} "
                f"| {r['exact_oracle_threshold'] or 'reject'} | {p} | {r['p_min']} |"
            )
    return "\n".join(out) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=ROOT / "results",
        help="results folder to read (default: results/)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Markdown file to write (default: RESULTS_DIR/tables.md)",
    )
    args = parser.parse_args()
    parts = ["# Held-out and sensitivity tables\n"]
    for seed in SEEDS:
        parts.append(f"\n## Seed {seed}\n")
        parts.append(heldout_tables(args.results_dir, seed))
        parts.append(sensitivity_tables(args.results_dir, seed))
    output = args.output or args.results_dir / "tables.md"
    output.write_text("".join(parts), encoding="utf-8")
    print("written", output)


if __name__ == "__main__":
    main()
