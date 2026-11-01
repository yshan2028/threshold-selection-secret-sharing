#!/usr/bin/env python3
"""Post hoc checks of the primary-seed decisions with SciPy and statsmodels.

No new random draws. Prints, in order:
1. the largest difference between our Wilson bounds and statsmodels;
2. agreement with an oracle that knows the exact completion probability, and
   decisions that change with a Clopper-Pearson bound instead of Wilson;
3. exact probabilities inside the 95% held-out Wilson interval;
4. the drop in q that each selected threshold tolerates before missing p_min;
5. selected thresholds missing p_min under correlated (beta-binomial) responses;
6. decisions under other t_min fractions for the middle and high groups;
7. requirement misses of the three fixed thresholds.
"""

import argparse
import csv
import json
import math
import platform
import statistics
from pathlib import Path

import scipy
import statsmodels
from scipy.optimize import brentq
from scipy.stats import beta, betabinom, binom
from statsmodels.stats.proportion import proportion_confint

SLOTS = 3
PRIMARY_SEED = 20260928


def r_of(q, slots=SLOTS):
    return 1 - (1 - q) ** slots


def exact_p(t, n, q, slots=SLOTS):
    return binom.sf(t - 1, n, r_of(q, slots))


def t_min_for(context, n, fractions):
    return {
        "low": 2,
        "middle": math.ceil(fractions[0] * n),
        "high": math.ceil(fractions[1] * n),
    }[context]


def decide(candidates, t_min, p_min, key):
    feasible = [
        e["threshold"]
        for e in candidates
        if e["threshold"] >= t_min and e[key] >= p_min
    ]
    return max(feasible) if feasible else "reject"


def oracle(n, q, t_min, p_min, slots=SLOTS):
    feasible = [
        t for t in range(2, n + 1) if t >= t_min and exact_p(t, n, q, slots) >= p_min
    ]
    return max(feasible) if feasible else "reject"


def load(results):
    with open(
        results / "primary" / f"seed{PRIMARY_SEED}" / "decision_records.json"
    ) as f:
        records = json.load(f)
    path = results / "heldout" / f"seed{PRIMARY_SEED}" / "context_cells.csv"
    with open(path, newline="") as f:
        heldout = {
            (int(r["n"]), int(r["q_pct"]), r["context"]): r for r in csv.DictReader(f)
        }
    return records, heldout


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--results",
        type=Path,
        default=Path("results"),
        help="results folder to check (default: %(default)s)",
    )
    args = parser.parse_args()
    records, heldout = load(args.results)
    print(
        "Python",
        platform.python_version(),
        "SciPy",
        scipy.__version__,
        "statsmodels",
        statsmodels.__version__,
    )

    # 1. Wilson bounds against statsmodels; Clopper-Pearson bounds.
    max_diff = 0
    cells = []
    for rec in records:
        n, q = rec["n"], rec["q"]
        for context, cx in rec["contexts"].items():
            candidates = cx["candidate_evaluations"]
            alpha = 0.05 / len(candidates)
            for e in candidates:
                lower = proportion_confint(
                    e["successes"], e["trials"], alpha=2 * alpha, method="wilson"
                )[0]
                max_diff = max(max_diff, abs(lower - e["wilson_lower"]))
                e["cp"] = (
                    beta.ppf(alpha, e["successes"], e["trials"] - e["successes"] + 1)
                    if e["successes"] > 0
                    else 0.0
                )
            cells.append((n, q, context, cx, candidates))
    print("max |Wilson ours - statsmodels|", max_diff)

    # 2. Oracle agreement and Clopper-Pearson changes.
    agree = 0
    cp_changes = []
    rows = []
    for n, q, context, cx, candidates in cells:
        t_min, p_min = cx["minimum_threshold"], cx["p_min"]
        dw = decide(candidates, t_min, p_min, "wilson_lower")
        if not (
            dw == (cx["selected_threshold"] or "reject")
            or (dw == "reject" and cx["decision"] == "reject")
        ):
            raise RuntimeError(f"decision not reproduced: {(n, q, context, dw)}")
        dc = decide(candidates, t_min, p_min, "cp")
        agree += dw == oracle(n, q, t_min, p_min)
        if dc != dw:
            cp_changes.append((n, q, context, dw, dc))
        rows.append((n, q, context, t_min, p_min, dw))
    print("decisions equal to oracle", agree, "/45")
    print("Clopper-Pearson changes", cp_changes)

    # 3. Simulator check: exact probability inside the held-out Wilson interval.
    inside = total = 0
    misses = []
    for n, q, context, _, _, dw in rows:
        if dw == "reject":
            continue
        cell = heldout[(n, round(q * 100), context)]
        p = exact_p(dw, n, q)
        lo, hi = float(cell["rule_wilson_low"]), float(cell["rule_wilson_high"])
        total += 1
        if lo <= p <= hi:
            inside += 1
        else:
            misses.append(
                (n, q, context, dw, float(round(p, 4)), round(lo, 4), round(hi, 4))
            )
    print("exact P inside held-out 95% Wilson", inside, "/", total, misses)

    # 4. Misspecification margin in q.
    margins = []
    for n, q, context, _, p_min, dw in rows:
        if dw == "reject":
            continue

        def gap(qq, dw=dw, n=n, p_min=p_min):
            return exact_p(dw, n, qq) - p_min

        if gap(q) < 0:
            margins.append((0, n, q, context))
            continue
        qq = brentq(gap, 1e-6, q) if gap(1e-6) < 0 else 0
        margins.append((round(q - qq, 4), n, q, context, dw))
    margins.sort()
    print("q-margin min 5", margins[:5])
    print("median margin", round(statistics.median(m[0] for m in margins), 4))
    print(
        "count margin<0.02",
        sum(m[0] < 0.02 for m in margins),
        "<0.05",
        sum(m[0] < 0.05 for m in margins),
    )

    # 5. Correlated responses: beta-binomial number of delivered shares.
    for rho in (0.01, 0.05, 0.10):
        bad = []
        for n, q, context, _, p_min, dw in rows:
            if dw == "reject":
                continue
            r = r_of(q)
            a = r * (1 - rho) / rho
            b = (1 - r) * (1 - rho) / rho
            p = betabinom.sf(dw - 1, n, a, b)
            if p < p_min:
                bad.append((n, round(q * 100), context, dw, float(round(p, 3))))
        print("rho", rho, "selected missing p_min", len(bad), bad[:6])

    # 6. Other t_min fractions, using the stored bounds.
    for fractions in ((0.5, 0.7), (0.6, 0.8), (0.7, 0.9)):
        rejected = violations = equal_oracle = changed = 0
        for n, q, context, cx, candidates in cells:
            tm = t_min_for(context, n, fractions)
            p_min = cx["p_min"]
            d = decide(candidates, tm, p_min, "wilson_lower")
            rejected += d == "reject"
            equal_oracle += d == oracle(n, q, tm, p_min)
            if d != "reject" and not (d >= tm and exact_p(d, n, q) >= p_min):
                violations += 1
            base = decide(candidates, cx["minimum_threshold"], p_min, "wilson_lower")
            changed += d != base
        print(
            "fractions",
            fractions,
            "rejected",
            rejected,
            "exact violations",
            violations,
            "equal oracle",
            equal_oracle,
            "changed vs primary",
            changed,
        )

    # 7. Fixed thresholds against both requirements.
    for name, rule in (
        ("t5", lambda n: 5),
        ("c06", lambda n: math.ceil(0.6 * n)),
        ("c08", lambda n: math.ceil(0.8 * n)),
    ):
        miss_t = miss_p = ok = 0
        for n, q, _, t_min, p_min, _ in rows:
            t = min(rule(n), n)
            if t < t_min:
                miss_t += 1
            elif exact_p(t, n, q) < p_min:
                miss_p += 1
            else:
                ok += 1
        print(name, "ok", ok, "miss tmin", miss_t, "miss pmin", miss_p)


if __name__ == "__main__":
    main()
