"""P1-1 and P1-2 of the mock review. No random draws.
Variants (E2-D definitions): V0 max F; V1 min feasible; V2 monotone cap; V3 no n-of-n.
Collusion: P(Z>=t), Z~Bin(n,p), p an assumed independent corruption probability.
"""
import csv, json, sys
from math import comb
from pathlib import Path
HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "scripts"))
import operating_characteristics as oc  # noqa: E402
NS, QS, G = (5, 7, 9, 11, 15), (60, 80, 95), ("low", "middle", "high")
PMIN = {"low": .8, "middle": .9, "high": .95}
VAR = "wilson_split"


def P(t, n, q):
    r = 1 - (1 - q / 100) ** 3
    return sum(comb(n, k) * r**k * (1 - r) ** (n - k) for k in range(t, n + 1))


def tail(t, n, p):
    return sum(comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(t, n + 1))


dec = {}
for r in csv.DictReader(open(REPO / "results/heldout/seed20260928/decisions.csv")):
    dec[(int(r["n"]), int(r["q_pct"]), r["context"])] = int(r["selected_threshold"]) if r["selected_threshold"] else None
assert sum(v is not None for v in dec.values()) == 42


def variant(name):
    out = {}
    for n in NS:
        for q in QS:
            cap = None
            for g in ("high", "middle", "low"):
                d = dec[(n, q, g)]
                if d is None:
                    out[(n, q, g)] = None
                    continue
                t = d
                if name == "V1": t = oc.t_min_int(g, n)
                if name == "V3": t = min(d, n - 1)
                if name == "V2":
                    t = d if cap is None else min(d, cap)
                    cap = t
                out[(n, q, g)] = t
    return out


def expected_unsafe(name):
    """Exact expectation over repeated calibration, m=1000."""
    total = 0.0
    for n in NS:
        k = {g: oc.critical_count(oc.lower_bounds(VAR, n), PMIN[g]) for g in G}
        for q in QS:
            pr = {t: P(t, n, q) for t in range(2, n + 1)}
            pm = {g: oc.selection_distribution(pr, oc.t_min_int(g, n), k[g])[0] for g in G}
            for g in G:
                if name == "V0":
                    total += sum(v for t, v in pm[g].items() if pr[t] < PMIN[g])
                elif name == "V1":
                    tm = oc.t_min_int(g, n)
                    total += pm[g] and sum(pm[g].values()) * (pr[tm] < PMIN[g])
                elif name == "V3":
                    total += sum(v for t, v in pm[g].items() if pr[min(t, n - 1)] < PMIN[g])
    return total


res = {}
base = variant("V0")
for name in ("V0", "V1", "V2", "V3"):
    d = variant(name)
    sel = {c: t for c, t in d.items() if t is not None}
    assert all(t >= oc.t_min_int(c[2], c[0]) and P(t, c[0], c[1]) >= PMIN[c[2]] for c, t in sel.items()), name
    inv = sum(1 for n in NS for q in QS if d[(n, q, "low")] and d[(n, q, "high")] and d[(n, q, "low")] > d[(n, q, "high")])
    row = dict(selected=len(sel), changed=sum(sel[c] != base[c] for c in sel),
               steps=sum(base[c] - sel[c] for c in sel), inversions=inv,
               n_of_n=sum(t == c[0] for c, t in sel.items()),
               mean_tol=sum(c[0] - t for c, t in sel.items()) / len(sel),
               mean_P=sum(P(t, c[0], c[1]) for c, t in sel.items()) / len(sel),
               min_margin=min(P(t, c[0], c[1]) - PMIN[c[2]] for c, t in sel.items()))
    row["e_unsafe"] = expected_unsafe(name) if name != "V2" else None
    for p in (.05, .10, .20, .30):
        row[f"coll_{p}"] = {g: sum(tail(t, c[0], p) for c, t in sel.items() if c[2] == g) / max(1, sum(c[2] == g for c in sel)) for g in G}
        row[f"collmax_{p}"] = max(tail(t, c[0], p) for c, t in sel.items())
    res[name] = row
# fixed thresholds over all 45 cells, for context
fx = {}
for name, f in (("t5", lambda n: 5), ("t06", lambda n: (3 * n + 4) // 5), ("t08", lambda n: (4 * n + 4) // 5)):
    fx[name] = {f"mean_{p}": sum(tail(f(n), n, p) for n in NS) / len(NS) for p in (.05, .10, .20, .30)}
    fx[name].update({f"n{n}": f(n) for n in NS})
    fx[name]["by_n_0.2"] = {n: tail(f(n), n, .2) for n in NS}
# per-n collusion of rule, policy minimum in high group
tm = {f"{g}_n{n}_p{p}": tail(oc.t_min_int(g, n), n, p) for g in ("middle", "high") for n in NS for p in (.1, .2)}
json.dump(dict(variants=res, fixed=fx, tmin=tm), open(HERE / "p1_results.json", "w"), indent=1)
for k, v in res.items():
    print(k, {a: (round(b, 4) if isinstance(b, float) else b) for a, b in v.items() if not a.startswith("coll")})
    print("   coll .10", {g: round(x, 5) for g, x in v["coll_0.1"].items()}, "max", round(v["collmax_0.1"], 5), "| .20", {g: round(x, 4) for g, x in v["coll_0.2"].items()}, "max", round(v["collmax_0.2"], 4), "| .30", {g: round(x, 4) for g, x in v["coll_0.3"].items()}, "max", round(v["collmax_0.3"], 4))
for k, v in fx.items():
    print(k, {a: round(b, 5) for a, b in v.items() if a.startswith("mean")}, {n: round(x, 4) for n, x in v["by_n_0.2"].items()})
print({k: round(v, 5) for k, v in tm.items() if k.startswith("high") and "p0.2" in k})
worst = sorted(((tail(t, c[0], .2), c, t) for c, t in dec.items() if t), reverse=True)[:5]
print([(round(a, 4), c, t) for a, c, t in worst])
