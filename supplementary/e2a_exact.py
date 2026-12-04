"""E2-A as an exact calculation: correlated responses in calibration and deployment.

Model M1-MP from _expert-panel-2026-10-28/stats_experiment_design_E2.md, section 3.2:
per-request latent U ~ Beta(q'k,(1-q')k), k=(1-rho)/rho, slots i.i.d. given U, three slots,
q' solved so that E[(1-U)^3]=(1-q)^3. Requests stay independent of each other.
CAL: calibration under rho. MIS: calibration under rho=0, deployment under rho.
Reuses the repository's lower_bounds/critical_count/selection_distribution. No random draws.
"""
import csv, json, sys
from fractions import Fraction as Fr
from math import comb
from pathlib import Path
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "scripts"))
import operating_characteristics as oc  # noqa: E402

NS, QS, GROUPS = (5, 7, 9, 11, 15), (60, 80, 95), ("low", "middle", "high")
PMIN = {"low": 0.80, "middle": 0.90, "high": 0.95}
RHOS = (0.0, 0.02, 0.05, 0.10, 0.20)
VAR = "wilson_split"


def qprime(q, rho):
    if rho == 0:
        return q
    kap = (1 - rho) / rho
    lo, hi = q, 0.99999
    target = (1 - q) ** 3
    for _ in range(200):
        mid = (lo + hi) / 2
        b = (1 - mid) * kap
        v = (b / kap) * ((b + 1) / (kap + 1)) * ((b + 2) / (kap + 2))
        lo, hi = (mid, hi) if v > target else (lo, mid)
    return (lo + hi) / 2


def probs(n, q, rho):
    """Exact P(at least t delivered) under M1-MP, rational arithmetic to avoid cancellation."""
    if rho == 0:
        r = Fr(1) - Fr(1 - q).limit_denominator(100) ** 3
        pk = [comb(n, k) * r**k * (1 - r) ** (n - k) for k in range(n + 1)]
    else:
        kap = Fr((1 - rho) / rho).limit_denominator(10**9)
        b = (1 - Fr(qprime(q, rho)).limit_denominator(10**12)) * kap
        mom = [Fr(1)]
        for i in range(3 * n):
            mom.append(mom[-1] * (b + i) / (kap + i))
        pk = []
        for k in range(n + 1):  # E[(1-x)^k x^(n-k)], x=(1-U)^3
            s = sum(comb(k, i) * (-1) ** i * mom[3 * (i + n - k)] for i in range(k + 1))
            pk.append(comb(n, k) * s)
    assert abs(float(sum(pk)) - 1) < 1e-12
    return {t: float(sum(pk[t:])) for t in range(2, n + 1)}


def main():
    dec = {}
    for r in csv.DictReader(open(REPO / "results/heldout/seed20260928/context_cells.csv")):
        dec[(int(r["n"]), int(r["q_pct"]), r["context"])] = r["selected_threshold"]
    base = {(n, q): probs(n, q / 100, 0.0) for n in NS for q in QS}
    rows = []
    for rho in RHOS:
        row = dict(rho=rho, cal_unsafe=0.0, cal_max=0.0, cal_rej=0.0, cal_eq=0.0, mis_unsafe=0.0, mis_max=0.0,
                   mis_primary=0, oracle_rej=0, fixed5=0, fixed06=0, fixed08=0)
        for n in NS:
            k = {g: oc.critical_count(oc.lower_bounds(VAR, n), PMIN[g]) for g in GROUPS}
            for q in QS:
                P = probs(n, q / 100, rho)
                for g in GROUPS:
                    tm, pm = oc.t_min_int(g, n), PMIN[g]
                    orc = oc.oracle_threshold(P, tm, pm)
                    row["oracle_rej"] += orc is None
                    pmf_c, rej_c, _ = oc.selection_distribution(P, tm, k[g])
                    u = sum(v for t, v in pmf_c.items() if P[t] < pm)
                    row["cal_unsafe"] += u; row["cal_max"] = max(row["cal_max"], u); row["cal_rej"] += rej_c
                    row["cal_eq"] += rej_c if orc is None else pmf_c[orc]
                    pmf_m, _, _ = oc.selection_distribution(base[(n, q)], tm, k[g])
                    u = sum(v for t, v in pmf_m.items() if P[t] < pm)
                    row["mis_unsafe"] += u; row["mis_max"] = max(row["mis_max"], u)
                    d = dec[(n, q, g)]
                    if d and P[int(float(d))] < pm:
                        row["mis_primary"] += 1
                    for name, t in (("fixed5", 5), ("fixed06", (3 * n + 4) // 5), ("fixed08", (4 * n + 4) // 5)):
                        row[name] += P[min(t, n)] < pm
        rows.append(row)
        print({a: (round(b, 4) if isinstance(b, float) else b) for a, b in row.items()})
    (HERE / "e2a_exact_results.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
