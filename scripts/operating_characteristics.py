#!/usr/bin/env python3
"""Exact operating characteristics of the rule under repeated calibration.

For every context cell, gives the probability of each decision (each
threshold or a rejection) over calibration records of 1,000 runs, for the
paper's rule and four variants. Because the count k_t of runs with at least
t shares is non-increasing in t and the lower bound grows with k, the rule
selects at least t exactly when k_t reaches a critical count k*, and k_t is
binomial; no simulation is needed. Also writes the level curve near p_min, a
drift between calibration and deployment q, a Monte Carlo cross-check that
measures the selection effect at the chosen threshold, and a comparison with
the stored decisions of the seeds. Criteria: docs/preregistered_expectations.md.

The exact part uses the standard library; Clopper-Pearson bounds need SciPy
and the Monte Carlo needs NumPy.
"""

from __future__ import annotations

import argparse
import math
from fractions import Fraction
from pathlib import Path

import threshold_rule as tr

M = tr.CALIBRATION_RUNS
VARIANTS = ("plugin", "wilson_split", "wilson_unsplit", "cp_split", "cp_unsplit")
PAPER_RULE = "wilson_split"
MC_DRAWS = 20_000
MC_SEED = 20261028
MC_STREAM = 1
CHECK_CELLS = ((5, 60, "high"), (11, 80, "middle"), (15, 60, "middle"))
Z_LIMIT = 4.0
LEVEL_LIMIT = 0.05
STRESS_P_MIN = (0.80, 0.90, 0.95)
STRESS_D = (0.0, 0.005, 0.01, 0.02, 0.03)
DRIFT = (0.0, 0.02, 0.05, 0.10)
MIN_SELECTIONS_PER_CELL = 1000
PRIMARY_SEED = 20260928
SECOND_SEED = 20261010
PREREGISTRATION = tr.ROOT / "docs" / "preregistered_expectations.md"


# --- exact distribution -----------------------------------------------------


def t_min_int(context: str, n: int) -> int:
    """Integer form of the policy minimum: 2, ceil(0.6n), ceil(0.8n)."""
    return {"low": 2, "middle": (3 * n + 4) // 5, "high": (4 * n + 4) // 5}[context]


def binom_tail(m: int, p: float, k: int) -> float:
    """Pr(Binomial(m, p) >= k)."""
    if k <= 0:
        return 1.0
    if k > m or p <= 0.0:
        return 0.0
    if p >= 1.0:
        return 1.0
    return math.fsum(
        math.comb(m, j) * p**j * (1 - p) ** (m - j) for j in range(k, m + 1)
    )


def per_candidate_alpha(variant: str, n: int) -> float | None:
    if variant == "plugin":
        return None
    if variant.endswith("_split"):
        return tr.FAMILY_ALPHA / (n - 1)
    return tr.FAMILY_ALPHA


def lower_bounds(variant: str, n: int, m: int = M) -> list[float]:
    """Lower bound of the variant for k = 0..m successes out of m runs."""
    alpha = per_candidate_alpha(variant, n)
    if variant == "plugin":
        return [k / m for k in range(m + 1)]
    if variant.startswith("wilson"):
        return [tr.wilson_lower(k, m, alpha) for k in range(m + 1)]
    import numpy as np
    from scipy.stats import beta

    ks = np.arange(1, m + 1)
    return [0.0] + [float(x) for x in beta.ppf(alpha, ks, m - ks + 1)]


def critical_count(bounds: list[float], p_min: float) -> int:
    """Smallest k whose lower bound reaches p_min (len(bounds) if none)."""
    tr.require(
        all(a <= b for a, b in zip(bounds, bounds[1:])),
        "lower bound is not monotone in k",
    )
    return next((k for k, value in enumerate(bounds) if value >= p_min), len(bounds))


def selection_distribution(
    probs: dict[int, float], t_min: int, k_star: int, m: int = M
) -> tuple[dict[int, float], float, dict[int, float]]:
    """Exact pmf of the selected threshold, the rejection probability, and
    Pr(selected >= t), for candidates t >= t_min with P_t = probs[t]."""
    ts = sorted(t for t in probs if t >= t_min)
    at_least = {t: binom_tail(m, probs[t], k_star) for t in ts}
    at_least[ts[-1] + 1] = 0.0
    pmf = {t: max(0.0, at_least[t] - at_least[t + 1]) for t in ts}
    reject = binom_tail(m, 1 - probs[ts[0]], m - k_star + 1)
    return pmf, reject, at_least


def oracle_threshold(probs: dict[int, float], t_min: int, p_min: float) -> int | None:
    feasible = [t for t, p in probs.items() if t >= t_min and p >= p_min]
    return max(feasible) if feasible else None


def first_unsafe(probs: dict[int, float], t_min: int, p_min: float) -> int | None:
    unsafe = [t for t, p in probs.items() if t >= t_min and p < p_min]
    return min(unsafe) if unsafe else None


def cell_row(variant, n, q_pct, context, bounds, alpha):
    q = q_pct / 100
    t_min = t_min_int(context, n)
    p_min = tr.CONTEXT_POLICY[context]["p_min"]
    probs = {t: tr.exact_completion(n, t, q) for t in range(2, n + 1)}
    k_star = critical_count(bounds, p_min)
    pmf, reject, at_least = selection_distribution(probs, t_min, k_star)
    oracle = oracle_threshold(probs, t_min, p_min)
    t0 = first_unsafe(probs, t_min, p_min)
    selected = 1 - reject
    row = {
        "variant": variant,
        "n": n,
        "q_pct": q_pct,
        "context": context,
        "t_min": t_min,
        "p_min": p_min,
        "alpha": "" if alpha is None else alpha,
        "k_crit": k_star,
        "oracle_t": "" if oracle is None else oracle,
        "p_oracle": "" if oracle is None else probs[oracle],
        "p_next": "" if t0 is None else probs[t0],
        "p_reject": reject,
        "p_eq_oracle": reject if oracle is None else pmf[oracle],
        "p_stepdown": math.fsum(
            pmf[t] for t in pmf if oracle is not None and t < oracle
        ),
        "p_unnecessary_reject": 0.0 if oracle is None else reject,
        "p_unsafe": 0.0 if t0 is None else at_least[t0],
        "e_t_given_selected": (
            math.fsum(t * p for t, p in pmf.items()) / selected if selected else ""
        ),
    }
    return row, pmf, probs


def drift_unsafe(pmf, n, q_pct, context, delta):
    """Pr(unsafe) when calibrated at q but deployed at q - delta."""
    p_min = tr.CONTEXT_POLICY[context]["p_min"]
    q = q_pct / 100 - delta
    return math.fsum(p for t, p in pmf.items() if tr.exact_completion(n, t, q) < p_min)


# --- Monte Carlo ------------------------------------------------------------


def multinomial_draws(n, q_pct, draws=MC_DRAWS):
    """k[r, t] = runs with at least t shares, for each simulated record r."""
    import numpy as np

    r = 1 - (1 - q_pct / 100) ** tr.RESPONSE_SLOTS
    pmf = np.array([math.comb(n, a) * r**a * (1 - r) ** (n - a) for a in range(n + 1)])
    rng = np.random.default_rng(
        np.random.SeedSequence([MC_SEED, MC_STREAM, n, q_pct, 0])
    )
    counts = rng.multinomial(M, pmf / pmf.sum(), size=draws)
    return np.cumsum(counts[:, ::-1], axis=1)[:, ::-1]


def simulate_selection(k, t_min, k_star):
    """Selected threshold per simulated record (0 = reject)."""
    import numpy as np

    ok = k[:, t_min:] >= k_star
    tr.require(
        bool((ok == np.cumprod(ok, axis=1).astype(bool)).all()),
        "selection set is not a prefix",
    )
    count = ok.sum(axis=1)
    return np.where(count > 0, t_min + count - 1, 0)


def z_score(freq, p, draws=MC_DRAWS):
    if p <= 0.0 or p >= 1.0:
        return 0.0 if freq == p else math.inf
    return (freq - p) / math.sqrt(p * (1 - p) / draws)


# --- inputs from the seeds ---------------------------------------------------


def stored_decisions(results: Path, seeds_dir: Path) -> dict[str, list[dict]]:
    folders = {
        str(PRIMARY_SEED): results / "heldout" / f"seed{PRIMARY_SEED}",
        str(SECOND_SEED): results / "heldout" / f"seed{SECOND_SEED}",
    }
    for seed in (seeds_dir / "seeds.txt").read_text().split():
        folders[seed] = seeds_dir / f"seed{seed}"
    return {seed: tr.read_csv(path / "decisions.csv") for seed, path in folders.items()}


def mean(values):
    return math.fsum(values) / len(values)


def sd(values):
    mu = mean(values)
    return math.sqrt(math.fsum((x - mu) ** 2 for x in values) / (len(values) - 1))


# --- main ---------------------------------------------------------------------


def run(results: Path, seeds_dir: Path, out: Path) -> None:
    import numpy as np

    for n in tr.COMMITTEE_SIZES:
        for context in tr.CONTEXT_ORDER:
            tr.require(
                t_min_int(context, n) == tr.threshold_minimum(context, n),
                "integer t_min differs from the policy",
            )
    bounds = {(v, n): lower_bounds(v, n) for v in VARIANTS for n in tr.COMMITTEE_SIZES}
    for (v, n), values in bounds.items():
        for p_min in STRESS_P_MIN:
            k = critical_count(values, p_min)
            if v == "plugin":
                tr.require(k == math.ceil(Fraction(str(p_min)) * M), "plug-in k*")
            elif v.startswith("wilson"):
                alpha = per_candidate_alpha(v, n)
                tr.require(
                    tr.wilson_lower(k, M, alpha) >= p_min
                    and tr.wilson_lower(k - 1, M, alpha) < p_min,
                    "Wilson k* is not the smallest passing count",
                )

    cells, pmf_rows, drift_rows, stress_rows = [], [], [], []
    exact = {}
    for v in VARIANTS:
        for n in tr.COMMITTEE_SIZES:
            alpha = per_candidate_alpha(v, n)
            for q_pct in (60, 80, 95):
                for context in tr.CONTEXT_ORDER:
                    row, pmf, probs = cell_row(
                        v, n, q_pct, context, bounds[(v, n)], alpha
                    )
                    cells.append(row)
                    exact[(v, n, q_pct, context)] = (row, pmf, probs)

    # Monte Carlo: one set of draws per (n, q), shared by groups and variants.
    grid = {
        v: {k: np.zeros(MC_DRAWS, dtype=np.int64) for k in ("rej", "eq", "uns", "nsd")}
        for v in VARIANTS
    }
    selection = {
        (v, c): {"sel": 0, "above": 0, "opt": 0.0}
        for v in VARIANTS
        for c in tr.CONTEXT_ORDER
    }
    cell_mc = {}
    for n in tr.COMMITTEE_SIZES:
        for q_pct in (60, 80, 95):
            k = multinomial_draws(n, q_pct)
            for v in VARIANTS:
                lookup = np.array(bounds[(v, n)])
                for context in tr.CONTEXT_ORDER:
                    row, pmf, probs = exact[(v, n, q_pct, context)]
                    sel = simulate_selection(k, row["t_min"], row["k_crit"])
                    oracle = row["oracle_t"] or None
                    outcomes = [("reject", 0, row["p_reject"])] + [
                        (str(t), t, p) for t, p in pmf.items()
                    ]
                    zs = []
                    for label, code, p in outcomes:
                        freq = float((sel == code).mean())
                        z = z_score(freq, p)
                        zs.append(abs(z))
                        pmf_rows.append(
                            {
                                "variant": v,
                                "n": n,
                                "q_pct": q_pct,
                                "context": context,
                                "outcome": label,
                                "p_exact": p,
                                "mc_frequency": freq,
                                "z": z,
                            }
                        )
                    reject = sel == 0
                    unsafe = np.zeros(MC_DRAWS, dtype=bool)
                    for t in pmf:
                        if probs[t] < row["p_min"]:
                            unsafe |= sel == t
                    if oracle is None:
                        eq, nsd = reject, np.zeros(MC_DRAWS, dtype=bool)
                    else:
                        eq = sel == oracle
                        nsd = reject | ((sel > 0) & (sel < oracle))
                    g = grid[v]
                    g["rej"] += reject
                    g["eq"] += eq
                    g["uns"] += unsafe
                    g["nsd"] += nsd
                    chosen = np.flatnonzero(~reject)
                    t_sel = sel[chosen]
                    k_sel = k[chosen, t_sel]
                    p_true = np.array([0.0] * (n + 1))
                    for t, p in probs.items():
                        p_true[t] = p
                    above = int((lookup[k_sel] > p_true[t_sel]).sum())
                    optimism = float((k_sel / M - p_true[t_sel]).sum())
                    s = selection[(v, context)]
                    s["sel"] += len(chosen)
                    s["above"] += above
                    s["opt"] += optimism
                    cell_mc[(v, n, q_pct, context)] = {
                        "mc_p_reject": float(reject.mean()),
                        "mc_p_unsafe": float(unsafe.mean()),
                        "mc_max_abs_z": max(zs),
                        "mc_selections": len(chosen),
                        "mc_p_lower_above_true": (
                            above / len(chosen) if len(chosen) else ""
                        ),
                    }
    for row in cells:
        row.update(cell_mc[(row["variant"], row["n"], row["q_pct"], row["context"])])

    for v in VARIANTS:
        for n in tr.COMMITTEE_SIZES:
            for p_min in STRESS_P_MIN:
                k_star = critical_count(bounds[(v, n)], p_min)
                stress = {"variant": v, "n": n, "p_min": p_min, "k_crit": k_star}
                for d in STRESS_D:
                    stress[f"d_{d:g}"] = binom_tail(M, p_min - d, k_star)
                stress_rows.append(stress)
        for delta in DRIFT:
            values = [
                drift_unsafe(pmf, key[1], key[2], key[3], delta)
                for key, (_, pmf, _) in exact.items()
                if key[0] == v
            ]
            drift_rows.append(
                {
                    "variant": v,
                    "delta_q": delta,
                    "e_unsafe_cells": math.fsum(values),
                    "max_cell_p_unsafe": max(values),
                }
            )

    summary_rows = []
    for v in VARIANTS:
        rows = [r for r in cells if r["variant"] == v]
        g = grid[v]
        sel_total = sum(selection[(v, c)]["sel"] for c in tr.CONTEXT_ORDER)
        above_total = sum(selection[(v, c)]["above"] for c in tr.CONTEXT_ORDER)
        opt_total = math.fsum(selection[(v, c)]["opt"] for c in tr.CONTEXT_ORDER)
        summary_rows.append(
            {
                "variant": v,
                "e_unsafe_cells": math.fsum(r["p_unsafe"] for r in rows),
                "max_cell_p_unsafe": max(r["p_unsafe"] for r in rows),
                "e_rejections": math.fsum(r["p_reject"] for r in rows),
                "e_eq_oracle": math.fsum(r["p_eq_oracle"] for r in rows),
                "e_unnecessary_or_stepdown": math.fsum(
                    r["p_unnecessary_reject"] + r["p_stepdown"] for r in rows
                ),
                "mc_mean_rejections": float(g["rej"].mean()),
                "mc_sd_rejections": float(g["rej"].std(ddof=1)),
                "mc_mean_eq_oracle": float(g["eq"].mean()),
                "mc_sd_eq_oracle": float(g["eq"].std(ddof=1)),
                "mc_mean_unnecessary_or_stepdown": float(g["nsd"].mean()),
                "mc_sd_unnecessary_or_stepdown": float(g["nsd"].std(ddof=1)),
                "mc_p_any_unsafe": float((g["uns"] > 0).mean()),
                "mc_p_lower_above_true": above_total / sel_total,
                "mc_mean_optimism": opt_total / sel_total,
            }
        )

    coverage_rows = []
    for v in VARIANTS:
        for context in tr.CONTEXT_ORDER:
            s = selection[(v, context)]
            per_cell = [
                cell_mc[(v, n, q, context)]["mc_p_lower_above_true"]
                for n in tr.COMMITTEE_SIZES
                for q in (60, 80, 95)
                if cell_mc[(v, n, q, context)]["mc_selections"]
                >= MIN_SELECTIONS_PER_CELL
            ]
            coverage_rows.append(
                {
                    "variant": v,
                    "context": context,
                    "selections": s["sel"],
                    "p_lower_above_true": s["above"] / s["sel"],
                    "max_cell_p_lower_above_true": max(per_cell),
                    "mean_optimism": s["opt"] / s["sel"],
                }
            )

    # Seeds: observed counts and consistency of every stored decision.
    observed = tr.read_csv(seeds_dir / "summary.csv")
    seed_rows = []
    for r in observed:
        met, total = r["heldout_wilson_low_ge_pmin"].split("/")
        seed_rows.append(
            {
                "seed": r["seed"].split()[0],
                "rejected": int(r["rejected"]),
                "unnecessary_or_below_best": int(r["unnecessary_rejections"])
                + int(r["below_best"]),
                "oracle_agree": int(r["oracle_agree"]),
                "exact_violations": int(r["exact_violations"]),
                "heldout_wilson_low_below_pmin": int(total) - int(met),
            }
        )
    paper = next(r for r in summary_rows if r["variant"] == PAPER_RULE)
    keys = ("rejected", "unnecessary_or_below_best", "oracle_agree")
    sources = {
        "rejected": ("e_rejections", "mc_sd_rejections"),
        "unnecessary_or_below_best": (
            "e_unnecessary_or_stepdown",
            "mc_sd_unnecessary_or_stepdown",
        ),
        "oracle_agree": ("e_eq_oracle", "mc_sd_eq_oracle"),
    }
    seed_count = len(seed_rows)
    mean_row = {"seed": f"mean of {seed_count}"}
    exp_row = {"seed": "exact expectation"}
    sd_row = {"seed": "sd per seed (Monte Carlo)"}
    for key in seed_rows[0]:
        if key == "seed":
            continue
        mean_row[key] = mean([r[key] for r in seed_rows])
        exp_row[key] = paper[sources[key][0]] if key in sources else ""
        sd_row[key] = paper[sources[key][1]] if key in sources else ""
    exp_row["exact_violations"] = paper["e_unsafe_cells"]
    vs_seeds = seed_rows + [mean_row, exp_row, sd_row]

    decisions = stored_decisions(results, seeds_dir)
    checked = 0
    for seed, rows in decisions.items():
        for r in rows:
            row, pmf, _ = exact[
                (PAPER_RULE, int(r["n"]), int(r["q_pct"]), r["context"])
            ]
            t = r["selected_threshold"]
            p = pmf.get(int(t), 0.0) if t else row["p_reject"]
            tr.require(p > 0, f"seed {seed}: stored decision has probability 0")
            checked += 1

    # Criteria.
    check = [
        max(
            abs(r["z"])
            for r in pmf_rows
            if r["variant"] == PAPER_RULE and (r["n"], r["q_pct"], r["context"]) == cell
        )
        for cell in CHECK_CELLS
    ]
    oc2 = {}
    for key in keys[:2]:
        expected, spread = paper[sources[key][0]], paper[sources[key][1]]
        oc2[key] = {
            "observed_mean": mean_row[key],
            "expected": expected,
            "sd_per_seed": spread,
            "within_two_sd": abs(mean_row[key] - expected) <= 2 * spread,
            "z_of_mean": (mean_row[key] - expected) / (spread / math.sqrt(seed_count)),
        }
    paper_cov = [r for r in coverage_rows if r["variant"] == PAPER_RULE]
    criteria = {
        "OC1": {
            "cells": [list(c) for c in CHECK_CELLS],
            "max_abs_z_per_cell": check,
            "limit": Z_LIMIT,
            "pass": max(check) <= Z_LIMIT,
            "max_abs_z_all_cells_all_variants": max(
                abs(r["z"]) for r in pmf_rows if math.isfinite(r["z"])
            ),
            "outcomes_with_infinite_z": sum(
                not math.isfinite(r["z"]) for r in pmf_rows
            ),
        },
        "OC2": {
            "seeds": seed_count,
            **oc2,
            "pass": all(v["within_two_sd"] for v in oc2.values()),
        },
        "OC3": {
            "max_cell_p_unsafe": paper["max_cell_p_unsafe"],
            "limit": LEVEL_LIMIT,
            "pass": paper["max_cell_p_unsafe"] <= LEVEL_LIMIT,
        },
        "OC4": {
            "p_lower_above_true_by_group": {
                r["context"]: r["p_lower_above_true"] for r in paper_cov
            },
            "max_cell": max(r["max_cell_p_lower_above_true"] for r in paper_cov),
            "mean_optimism": paper["mc_mean_optimism"],
            "limit": LEVEL_LIMIT,
            "pass": all(r["p_lower_above_true"] <= LEVEL_LIMIT for r in paper_cov),
        },
        "stored_decisions_with_positive_probability": {
            "decisions": checked,
            "seeds": len(decisions),
            "pass": True,
        },
    }

    out.mkdir(parents=True, exist_ok=True)
    tr.write_csv(out / "cells.csv", cells)
    tr.write_csv(out / "selection_pmf.csv", pmf_rows)
    tr.write_csv(out / "grid_summary.csv", summary_rows)
    tr.write_csv(out / "boundary_stress.csv", stress_rows)
    tr.write_csv(out / "drift.csv", drift_rows)
    tr.write_csv(out / "selective_coverage.csv", coverage_rows)
    tr.write_csv(out / "vs_seeds.csv", vs_seeds)
    tr.write_json(out / "criteria.json", criteria)
    tr.write_json(
        out / "run_record.json",
        {
            "module_sha256": tr.sha256_file(Path(tr.__file__)),
            "script_sha256": tr.sha256_file(Path(__file__)),
            "preregistration_sha256": tr.sha256_file(PREREGISTRATION),
            "calibration_runs": M,
            "family_alpha": tr.FAMILY_ALPHA,
            "variants": list(VARIANTS),
            "monte_carlo_draws_per_condition": MC_DRAWS,
            "monte_carlo_seed_sequence": f"[{MC_SEED}, {MC_STREAM}, n, q_pct, 0]",
            "numpy_bit_generator": "PCG64",
            "seeds_compared": [r["seed"] for r in seed_rows],
        },
    )
    write_markdown(out / "summary.md", summary_rows, cells, stress_rows, drift_rows)
    for name, value in criteria.items():
        print(name, "PASS" if value["pass"] else "NOT MET")


def fmt(x, digits=4):
    return "" if x == "" else f"{x:.{digits}f}"


def write_markdown(path, summary_rows, cells, stress_rows, drift_rows):
    lines = [
        "# Operating characteristics over repeated calibration (m = 1,000)",
        "",
        "Expected counts over the 45 context cells; probabilities are exact.",
        "",
        "| Variant | E[unsafe] | Max cell P(unsafe) | E[rejections] "
        "| E[= oracle] | E[unnecessary or step-down] | P(any unsafe), MC |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in summary_rows:
        lines.append(
            f"| {r['variant']} | {fmt(r['e_unsafe_cells'])} "
            f"| {fmt(r['max_cell_p_unsafe'])} | {fmt(r['e_rejections'], 2)} "
            f"| {fmt(r['e_eq_oracle'], 2)} "
            f"| {fmt(r['e_unnecessary_or_stepdown'], 2)} "
            f"| {fmt(r['mc_p_any_unsafe'])} |"
        )
    lines += [
        "",
        "Cells where the paper's rule equals the oracle with probability below 0.99:",
        "",
        "| n | q (%) | Group | Oracle t | P at oracle | P(= oracle) "
        "| P(reject) | P(step-down) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in cells:
        if r["variant"] == PAPER_RULE and r["p_eq_oracle"] < 0.99:
            lines.append(
                f"| {r['n']} | {r['q_pct']} | {r['context']} | {r['oracle_t']} "
                f"| {fmt(r['p_oracle'])} | {fmt(r['p_eq_oracle'], 3)} "
                f"| {fmt(r['p_reject'], 3)} | {fmt(r['p_stepdown'], 3)} |"
            )
    lines += [
        "",
        "Probability of selecting a candidate whose true probability is "
        "p_min - d (n = 5 and n = 15 for the split variants):",
        "",
        "| Variant | n | p_min | k* | "
        + " | ".join(f"d = {d:g}" for d in STRESS_D)
        + " |",
        "|---|---|---|---|" + "---|" * len(STRESS_D),
    ]
    for r in stress_rows:
        if r["n"] in (5, 15) and (r["variant"].endswith("_split") or r["n"] == 5):
            lines.append(
                f"| {r['variant']} | {r['n']} | {r['p_min']:.2f} | {r['k_crit']} | "
                + " | ".join(fmt(r[f"d_{d:g}"]) for d in STRESS_D)
                + " |"
            )
    lines += [
        "",
        "Calibration at q, deployment at q - delta (paper's rule):",
        "",
        "| delta | E[unsafe cells] | Max cell P(unsafe) |",
        "|---|---|---|",
    ]
    for r in drift_rows:
        if r["variant"] == PAPER_RULE:
            lines.append(
                f"| {r['delta_q']:.2f} | {fmt(r['e_unsafe_cells'], 3)} "
                f"| {fmt(r['max_cell_p_unsafe'], 3)} |"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=tr.ROOT / "results",
        help="folder with heldout/seed*/decisions.csv of the two main seeds",
    )
    parser.add_argument(
        "--seeds-dir",
        type=Path,
        default=tr.ROOT / "results_seeds",
        help="folder with summary.csv, seeds.txt and seed<N>/decisions.csv",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    run(args.results_dir, args.seeds_dir, args.output_dir)


if __name__ == "__main__":
    main()
