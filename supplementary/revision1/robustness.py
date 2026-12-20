"""Base and recommended settings under within-request correlation and drift in q. Exact calculation,
no random draws. Writes robustness_results.json."""
import json
from common import G, HERE, NS, PMIN, QS, binom, completion, kcrit, oc, rate
import e2a_exact as e2a

SET = {"base": ("wilson_split", 0), "recommended": ("exact_unsplit", 1)}
K = {(n, g, r): kcrit(r, n, PMIN[g], 1000) for n in NS for g in G for r, _ in SET.values()}
GRID = [(n, q) for n in NS for q in QS]


def totals(cal, use, name):
    rule, cut = SET[name]
    unsafe = worst = rej = 0.0
    for n, q in GRID:
        for g in G:
            tm = oc.t_min_int(g, n)
            reach = {t: float(binom.sf(K[n, g, rule] - 1, 1000, cal[n, q][t]))
                     for t in range(tm, n - cut + 1)}
            u = sum(reach[t] - reach.get(t + 1, 0.0) for t in reach if use[n, q][t] < PMIN[g])
            unsafe += u
            worst = max(worst, u)
            rej += 1 - reach[tm]
    return dict(unsafe=unsafe, worst=worst, rejected=rej)


ind = {c: completion(c[0], rate(c[1])) for c in GRID}
out = {}
for rho in (0.05, 0.10, 0.20):
    cor = {(n, q): e2a.probs(n, q / 100, rho) for n, q in GRID}
    for s in SET:
        out[f"correlation {rho}|matched|{s}"] = totals(cor, cor, s)
        out[f"correlation {rho}|calibrated at 0|{s}"] = totals(ind, cor, s)
for d in (0.02, 0.05, 0.10):
    low = {(n, q): completion(n, 1 - (1 - (q / 100 - d)) ** 3) for n, q in GRID}
    for s in SET:
        out[f"drift {d}|{s}"] = totals(ind, low, s)
(HERE / "robustness_results.json").write_text(json.dumps(out, indent=1))
for k, v in out.items():
    print(k, {a: round(b, 4) for a, b in v.items()})
