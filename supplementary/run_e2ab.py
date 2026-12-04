"""E2-A simulation and E2-B. Requires numpy. Outputs JSON next to this file."""
import json, sys, time, platform
from pathlib import Path
from statistics import NormalDist
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "scripts"))
import e2a_exact as ex
import operating_characteristics as oc
NS, QS, G = (5, 7, 9, 11, 15), (60, 80, 95), ("low", "middle", "high")
PMIN = {"low": .8, "middle": .9, "high": .95}
M = 1000
SEEDS = [20260928] + [30000000 + 10000000 * i for i in range(12)]
PR = {}
def probs(n, q, rho):
    k = (n, q, rho)
    if k not in PR: PR[k] = ex.probs(n, q / 100, rho)
    return PR[k]
KS = {n: {g: oc.critical_count(oc.lower_bounds("wilson_split", n), PMIN[g]) for g in G} for n in NS}
def draw_u(rng, q, rho, size):
    if rho == 0: return np.full(size, q / 100.0)
    kap = (1 - rho) / rho; qp = ex.qprime(q / 100, rho)
    return rng.beta(qp * kap, (1 - qp) * kap, size)
def decide(kt, n, g):
    tm = oc.t_min_int(g, n); best = None
    for t in range(tm, n + 1):
        if kt[t] >= KS[n][g]: best = t
    return best
def wilson(k, N, z=1.959963984540054):
    p = k / N; d = 1 + z * z / N; c = p + z * z / (2 * N); h = z * ((p * (1 - p) / N + z * z / (4 * N * N)) ** .5)
    return (c - h) / d, (c + h) / d
def e2a():
    out = []
    for rho in (0.0, 0.02, 0.05, 0.10, 0.20):
        tot_cal = 0; rej = []; mis = []; inside = 0; selected = 0; oracle_eq = []; fix08 = []; diffs = []
        for s in SEEDS:
            c_uns = c_rej = m_uns = eq = 0
            for n in NS:
                for q in QS:
                    P = probs(n, q, rho); P0 = probs(n, q, 0.0)
                    rng = np.random.default_rng(np.random.SeedSequence([20261110, 1, s, n, q, int(rho * 1000)]))
                    U = draw_u(rng, q, rho, M); A = rng.binomial(n, 1 - (1 - U) ** 3)
                    kt = {t: int((A >= t).sum()) for t in range(2, n + 1)}
                    r0 = np.random.default_rng(np.random.SeedSequence([20261110, 2, s, n, q]))
                    A0 = r0.binomial(n, 1 - (1 - q / 100) ** 3, M)
                    k0 = {t: int((A0 >= t).sum()) for t in range(2, n + 1)}
                    for g in G:
                        d = decide(kt, n, g); d0 = decide(k0, n, g)
                        tm = oc.t_min_int(g, n); F = [t for t in range(tm, n + 1) if P[t] >= PMIN[g]]; orc = max(F) if F else None
                        eq += d == orc
                        if d is None: c_rej += 1
                        else:
                            c_uns += P[d] < PMIN[g]
                            h = np.random.default_rng(np.random.SeedSequence([20261110, 3, s, n, q, G.index(g), int(rho * 1000)]))
                            Uh = draw_u(h, q, rho, M); Ah = h.binomial(n, 1 - (1 - Uh) ** 3)
                            kk = int((Ah >= d).sum()); lo, hi = wilson(kk, M); selected += 1; inside += lo <= P[d] <= hi; diffs.append(kk / M - P[d])
                        if d0 is not None: m_uns += P[d0] < PMIN[g]
            tot_cal += c_uns; rej.append(c_rej); mis.append(m_uns); oracle_eq.append(eq)
        fx = sum(probs(n, q, rho)[(4 * n + 4) // 5] < PMIN[g] for n in NS for q in QS for g in G)
        out.append(dict(rho=rho, cal_unsafe_total=tot_cal, seeds=len(SEEDS), mean_rej=float(np.mean(rej)), min_rej=min(rej), max_rej=max(rej), mis_mean_unsafe=float(np.mean(mis)), mis_min=min(mis), mis_max=max(mis), mean_eq_oracle=float(np.mean(oracle_eq)), selected=selected, wilson_inside=inside, wilson_inside_share=inside / selected, mean_abs_diff=float(np.mean(np.abs(diffs))), fixed08_misses=int(fx)))
        print(out[-1], flush=True)
    return out
def e2b(reps=5000):
    res = []
    for rho in (0.10, 0.05):
        for B in (1, 10, 50, 200):
            nb = M // B
            s = dict(rho=rho, B=B, R1_e=0.0, R2_e=0.0, R1_max=0.0, R2_max=0.0, R1_rej=0.0, R2_rej=0.0, cells=[])
            for n in NS:
                z = NormalDist().inv_cdf(1 - .05 / (n - 1))
                for q in QS:
                    P = probs(n, q, rho)
                    rng = np.random.default_rng(np.random.SeedSequence([20261110, 4, n, q, B, int(rho * 1000)]))
                    U = draw_u(rng, q, rho, (reps, nb)); r = 1 - (1 - U) ** 3
                    A = rng.binomial(n, np.repeat(r, B, axis=1)).astype(np.int8) if B > 1 else rng.binomial(n, r).astype(np.int8)
                    Lr1 = {}; Lr2 = {}
                    for t in range(2, n + 1):
                        y = (A >= t)
                        kt = y.sum(1)
                        Lr1[t] = kt
                        if B == 1:
                            me = np.full(reps, float(M))
                        else:
                            yb = y.reshape(reps, nb, B).mean(2); ph = yb.mean(1)
                            msb = B * ((yb - ph[:, None]) ** 2).sum(1) / (nb - 1)
                            msw = (B * yb * (1 - yb)).sum(1) / (nb * (B - 1))
                            den = msb + (B - 1) * msw
                            icc = np.where(den > 0, np.maximum(0, (msb - msw) / np.where(den > 0, den, 1)), 0.0)
                            me = M / (1 + (B - 1) * icc)
                        ph = kt / M
                        L = (ph + z * z / (2 * me) - z * np.sqrt(ph * (1 - ph) / me + z * z / (4 * me * me))) / (1 + z * z / me)
                        Lr2[t] = L
                    for g in G:
                        tm = oc.t_min_int(g, n)
                        sel1 = np.zeros(reps, int); sel2 = np.zeros(reps, int)
                        for t in range(tm, n + 1):
                            sel1 = np.where(Lr1[t] >= KS[n][g], t, sel1); sel2 = np.where(Lr2[t] >= PMIN[g], t, sel2)
                        bad = np.array([0] + [0] + [P[t] < PMIN[g] for t in range(2, n + 1)])
                        u1 = bad[sel1].mean(); u2 = bad[sel2].mean()
                        s["R1_e"] += float(u1); s["R2_e"] += float(u2); s["R1_max"] = max(s["R1_max"], float(u1)); s["R2_max"] = max(s["R2_max"], float(u2))
                        s["R1_rej"] += float((sel1 == 0).mean()); s["R2_rej"] += float((sel2 == 0).mean())
                        s["cells"].append(dict(n=n, q=q, g=g, u1=float(u1), u2=float(u2)))
                    del A
            s["R1_cells_over_05"] = sum(c["u1"] > .05 for c in s["cells"]); s["R2_cells_over_05"] = sum(c["u2"] > .05 for c in s["cells"])
            print({k: v for k, v in s.items() if k != "cells"}, flush=True)
            res.append(s)
    return res
if __name__ == "__main__":
    t0 = time.time(); a = e2a(); t1 = time.time(); b = e2b(); t2 = time.time()
    rec = dict(python=platform.python_version(), numpy=np.__version__, machine=platform.machine(), seeds=SEEDS, m=M, secs_a=t1 - t0, secs_b=t2 - t1, script=__file__.split('/')[-1])
    json.dump(dict(e2a=a, e2b=b, run=rec), open(HERE / "e2ab_results.json", "w"), indent=1)
    print("done", rec)
