"""Analyses A, B, D, E, G (grid) and H of PLAN.md. Closed form; writes exact_results.json."""
import json
import statistics
import time
from itertools import product

from common import (G, HERE, NS, PMIN, QS, RECORDS, REPO, RULES, binom, completion, kcrit, math, oc,
                    rate, tr)
import e2a_exact as e2a
import local_nodes_comparators as tt


def law(P_cal, P_use, n, g, rule, m, tmin=None, cap=None):
    """Distribution of the selected threshold when the log follows P_cal."""
    tmin = oc.t_min_int(g, n) if tmin is None else tmin
    top = n if cap is None else cap
    ts = [t for t in range(tmin, top + 1)]
    k = kcrit(rule, n, PMIN[g], m)
    at = [float(binom.sf(k - 1, m, P_cal[t])) for t in ts] + [0.0]
    pmf = {t: max(0.0, at[i] - at[i + 1]) for i, t in enumerate(ts)}
    ok = [t for t in ts if P_use[t] >= PMIN[g]]
    orc = max(ok) if ok else None
    rej = 1 - at[0]
    return dict(unsafe=sum(v for t, v in pmf.items() if P_use[t] < PMIN[g]), rej=rej,
                below=0.0 if orc is None else rej + sum(v for t, v in pmf.items() if t < orc),
                full=pmf.get(n, 0.0))


def total(rows):
    out = {k: sum(r[k] for r in rows) for k in rows[0]}
    out["max_unsafe"] = max(r["unsafe"] for r in rows)
    return out


def primary_counts():
    return {(n, q): [sum(a >= t for a in log) for t in range(0, n + 1)]
            for n in NS for q in QS
            for log in [tr.calibration_counts(n, q / 100, tr.BASE_SEED)]}


def choose(k, n, g, rule, m=1000, cap=None, tmin=None):
    c = kcrit(rule, n, PMIN[g], m)
    ts = [t for t in range(oc.t_min_int(g, n) if tmin is None else tmin, (cap or n) + 1) if k[t] >= c]
    return max(ts) if ts else None


def part_a():
    res = {}
    for rule in RULES:
        rows = [law(completion(n, rate(q)), completion(n, rate(q)), n, g, rule, 1000)
                for n in NS for q in QS for g in G]
        res[rule] = total(rows)
    k = primary_counts()
    base = {(n, q, g): choose(k[n, q], n, g, "wilson_split") for n in NS for q in QS for g in G}
    wl = RECORDS
    prim = {}
    for rule in RULES:
        d = {c: choose(k[c[0], c[1]], c[0], c[2], rule) for c in base}
        bad = [c for c, t in d.items() if t and completion(c[0], rate(c[1]))[t] < PMIN[c[2]]]
        orc = {c: oc.oracle_threshold(completion(c[0], rate(c[1])), oc.t_min_int(c[2], c[0]), PMIN[c[2]])
               for c in d}
        prim[rule] = dict(selected=sum(t is not None for t in d.values()), unsafe=len(bad),
                          equals_oracle=sum(d[c] == orc[c] for c in d),
                          changed=[[*c, base[c], d[c]] for c in d if d[c] != base[c]],
                          coverage=sum(wl[c[2]] for c in d if d[c]) / (15 * sum(wl.values())),
                          full=sum(d[c] == c[0] for c in d))
    crit = {m: {g: {r: [kcrit(r, n, PMIN[g], m) for n in NS] for r in RULES} for g in G} for m in (128, 1000)}
    pilot = {}
    for line in open(REPO / "runs/cloud-aws-sydney-20261118-a/calibration.jsonl"):
        rec = json.loads(line)
        kk = [sum(c >= t for c in rec["counts"]) for t in range(6)]
        pilot[rec["condition"]] = {r: [choose(kk, 5, g, r, 128) for g in G] for r in RULES}
    return dict(expected=res, primary=prim, critical=crit, pilot=pilot)


def part_b():
    out = []
    for q, rho in product(QS, (0.02, 0.05, 0.10, 0.20)):
        qp = e2a.qprime(q / 100, rho)
        kap = (1 - rho) / rho
        a, b = qp * kap, (1 - qp) * kap
        mom = lambda j: math.prod((b + i) / (a + b + i) for i in range(j))
        r = 1 - mom(3)
        var = mom(6) - mom(3) ** 2
        out.append(dict(q=q, rho=rho, q_prime=qp, a=a, b=b, r=r, r_independent=rate(q),
                        custodian_corr=var / (r * (1 - r))))
    return out


def part_d():
    w = RECORDS
    s = sum(w.values())
    out = []
    for d, rule in product((0.0, 0.02, 0.05), ("wilson_split", "exact_unsplit")):
        pooled, separate = [], []
        for n, q in product(NS, QS):
            qs = {"low": min(99, q + 100 * d), "middle": q, "high": q - 100 * d}
            P = {g: completion(n, rate(qs[g])) for g in G}
            mix = {t: sum(w[g] * P[g][t] for g in G) / s for t in range(2, n + 1)}
            for g in G:
                pooled.append({**law(mix, P[g], n, g, rule, 1000), "g": g})
                separate.append({**law(P[g], P[g], n, g, rule, 1000), "g": g})
        strip = lambda L: [{k: v for k, v in r.items() if k != "g"} for r in L]
        out.append(dict(d=d, rule=rule, pooled=total(strip(pooled)), separate=total(strip(separate)),
                        pooled_by_group={g: sum(r["unsafe"] for r in pooled if r["g"] == g) for g in G}))
    return out


def part_e():
    w = RECORDS
    s = sum(w.values())
    cf = lambda f, n: math.ceil(round(f * n, 9))
    floors = {"0.5/0.7": (None, .5, .7), "0.6/0.8": (None, .6, .8), "0.7/0.9": (None, .7, .9),
              "common 0.6": (.6, .6, .6)}
    k = primary_counts()
    out = {}
    for name, f in floors.items():
        tm = lambda g, n: 2 if f[G.index(g)] is None else cf(f[G.index(g)], n)
        for rule in ("wilson_split", "exact_unsplit"):
            rows = [law(completion(n, rate(q)), completion(n, rate(q)), n, g, rule, 1000, tmin=tm(g, n))
                    for n in NS for q in QS for g in G]
            d = {(n, q, g): choose(k[n, q], n, g, rule, tmin=tm(g, n)) for n in NS for q in QS for g in G}
            cov = sum(w[c[2]] for c in d if d[c]) / (15 * s)
            cfh = sum(d[n, q, "high"] is not None for n in NS for q in QS) / 15
            unsafe = sum(1 for c, t in d.items() if t and completion(c[0], rate(c[1]))[t] < PMIN[c[2]])
            out[f"{name}|{rule}"] = dict(expected=total(rows), selected=sum(t is not None for t in d.values()),
                                         coverage=cov, cf_high=cfh, gain=cov - cfh,
                                         full=sum(d[c] == c[0] for c in d), unsafe_primary=unsafe)
    return out


def optimizer(n, tmin, rho, alpha, a=1.0, pref="tmin", weights=(.45, .20, .20, .15), high=False, p=.20):
    lo = max(tmin, math.ceil(round(tmin + rho * (n - tmin), 9)), math.ceil(2 * n / 3) if high else 2)
    T = range(lo, n + 1)
    tp = {"tmin": tmin, "0.8n": (4 * n + 4) // 5, "n": n}[pref]
    norm = lambda f: {t: (f(t) - min(map(f, T))) / (max(map(f, T)) - min(map(f, T)) + 1e-12) for t in T}
    L, Psi = norm(lambda t: t ** a), norm(lambda t: max(0, tp - t))
    J = {t: weights[0] * binom.sf(t - 1, n, p) + weights[1] * L[t] + weights[2] * Psi[t]
         + weights[3] * binom.cdf(t - 1, n, alpha) for t in T}
    return min(T, key=lambda t: (round(J[t], 12), t)), len(T)


def avail_weights(w4):
    k = (1 - w4) / .85
    return (.45 * k, .20 * k, .20 * k, w4)


MAPS = {"0/0.5/1": (0, .5, 1), "0/0.25/0.5": (0, .25, .5), "0/0/0": (0, 0, 0)}


def part_g():
    logs = {(n, q): statistics.fmean(tr.calibration_counts(n, q / 100, tr.BASE_SEED)) / n
            for n in NS for q in QS}
    out = []
    settings = product(MAPS, (.5, 1., 2.), ("tmin", "0.8n", "n"), (.15, .45, .70), ("log", "0.92"))
    for mp, a, pref, w4, src in settings:
        miss = full = single = 0
        for n, q in product(NS, QS):
            P = completion(n, rate(q))
            for g, x in zip(G, MAPS[mp]):
                rho = tt.risk_score([x] * 5, [x] * 5)
                t, size = optimizer(n, oc.t_min_int(g, n), rho, logs[n, q] if src == "log" else .92, a, pref,
                                    avail_weights(w4), high=g == "high")
                miss += P[t] < PMIN[g]; full += t == n; single += size == 1
        out.append(dict(map=mp, a=a, pref=pref, w4=w4, alpha=src, miss=miss, full=full, single=single))
    flags = []
    for red, dur in product((False, True), repeat=2):
        for x, g in zip((0, .5, 1), G):
            rho = tt.risk_score([x] * 5, [x] * 5, redistribute=red)
            tm = oc.t_min_int(g, 5)
            flags.append(dict(redistribute=red, long=dur, group=g, score=rho,
                              initial=math.ceil(round(tm + rho * (5 - tm), 9)),
                              t=tt.eq12(5, tm, rho, high=g == "high", redistribute=red, long=dur)))
    return dict(grid=out, flags=flags)


def part_h():
    out = {}
    for m in (128, 1000):
        for rule in ("wilson_split", "exact_unsplit"):
            t = []
            for _ in range(5):
                s = time.perf_counter()
                for n in NS:
                    for g in G:
                        kcrit(rule, n, PMIN[g], m)
                t.append((time.perf_counter() - s) / 15 * 1e6)
            out[f"setup_us_per_cutoff|{rule}|{m}"] = statistics.median(t)
    for n in (5, 15):
        counts, cut, tm = list(range(1000, 1000 - n - 1, -1)), 990, 2
        t = []
        for _ in range(20000):
            s = time.perf_counter()
            best = None   # the selection step itself: keep the largest passing candidate
            for x in range(tm, n + 1):
                if counts[x] >= cut:
                    best = x
            t.append(time.perf_counter() - s)
        out[f"lookup_us|n={n}"] = statistics.median(t) * 1e6
    return out


if __name__ == "__main__":
    res = dict(A=part_a(), B=part_b(), D=part_d(), E=part_e(), G=part_g(), H=part_h())
    (HERE / "exact_results.json").write_text(json.dumps(res, indent=1, default=float))
    A = res["A"]
    for r, v in A["expected"].items():
        p = A["primary"][r]
        print(r, {k: round(x, 5) for k, x in v.items()}, "| primary", p["selected"], p["unsafe"],
              p["equals_oracle"], round(100 * p["coverage"], 2), p["full"], p["changed"])
    print({m: {g: {r: v[0] for r, v in d.items()} for g, d in x.items()} for m, x in A["critical"].items()})
    for c, v in A["pilot"].items(): print(c, {r: x for r, x in v.items() if r != "point"})
    for b in res["B"]: print({k: round(v, 4) for k, v in b.items()})
    for d in res["D"]: print(d)
    for k, v in res["E"].items(): print(k, v)
    g = res["G"]["grid"]
    print("G miss range", min(x["miss"] for x in g), max(x["miss"] for x in g), len(g))
    for x in g:
        if x["a"] == 1 and x["pref"] == "tmin" and x["alpha"] == "log": print(x)
    print(res["G"]["flags"]); print(res["H"])
