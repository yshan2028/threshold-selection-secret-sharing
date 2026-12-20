"""Analysis C of PLAN.md: serial blocks, 20,000 logs of 1,000 requests each."""
import json
from statistics import NormalDist

from common import ALPHA, G, HERE, NS, PMIN, QS, beta_dist, kcrit, np, oc
import e2a_exact as e2a

M, REPS, RHO, CHUNK = 1000, 20000, 0.10, 4000


def main():
    res = []
    for B in (1, 10, 50, 200):
        nb = M // B
        cells = []
        for n, q in ((n, q) for n in NS for q in QS):
            P = e2a.probs(n, q / 100, RHO)
            kap, qp = (1 - RHO) / RHO, e2a.qprime(q / 100, RHO)
            z = NormalDist().inv_cdf(1 - ALPHA / (n - 1))
            kw = {g: kcrit("wilson_split", n, PMIN[g], M) for g in G}
            ke = {g: kcrit("exact_unsplit", n, PMIN[g], M) for g in G}
            kb = {g: kcrit("exact_unsplit", n, PMIN[g], nb) for g in G}
            hit = {(g, v): [0, 0] for g in G for v in ("std", "adj", "exact", "rec", "block", "recblock")}
            for c in range(REPS // CHUNK):
                rng = np.random.default_rng(np.random.SeedSequence([20261215, 1, n, q, B, c]))
                r = 1 - (1 - rng.beta(qp * kap, (1 - qp) * kap, (CHUNK, nb))) ** 3
                A = rng.binomial(n, np.repeat(r[:, :, None], B, axis=2)).astype(np.int8)
                sel = {k: np.zeros(CHUNK, int) for k in hit}
                for t in range(2, n + 1):
                    y = A >= t
                    s = y.sum(2).astype(float)
                    k = s.sum(1)
                    ph = k / M
                    if B == 1:
                        me = np.full(CHUNK, float(M))
                    else:
                        yb = s / B
                        msb = B * ((yb - ph[:, None]) ** 2).sum(1) / (nb - 1)
                        msw = (B * yb * (1 - yb)).sum(1) / (nb * (B - 1))
                        den = msb + (B - 1) * msw
                        icc = np.where(den > 0, np.maximum(0, (msb - msw) / np.where(den > 0, den, 1)), 0)
                        me = M / (1 + (B - 1) * icc)
                    # Wilson lower bound with the effective sample size me
                    L = ((ph + z * z / (2 * me) - z * np.sqrt(ph * (1 - ph) / me + z * z / (4 * me * me)))
                         / (1 + z * z / me))
                    first = y[:, :, 0].sum(1)
                    for g in G:
                        if t < oc.t_min_int(g, n):
                            continue
                        tests = (("std", k >= kw[g]), ("adj", L >= PMIN[g]),
                                 ("exact", k >= ke[g]), ("block", first >= kb[g]))
                        for v, ok in tests:
                            sel[g, v][ok] = t
                            # recommended setting: candidates up to n - 1
                            if v in ("exact", "block") and t < n:
                                sel[g, {"exact": "rec", "block": "recblock"}[v]][ok] = t
                for (g, v), s in sel.items():
                    bad = np.array([False, False] + [P[t] < PMIN[g] for t in range(2, n + 1)])
                    hit[g, v][0] += int(bad[s].sum())
                    hit[g, v][1] += int((s == 0).sum())
            for (g, v), (u, rj) in hit.items():
                cells.append(dict(n=n, q=q, g=g, v=v, unsafe=u, rej=rj))
        row = dict(B=B, blocks=nb, reps=REPS)
        for v in ("std", "adj", "exact", "rec", "block", "recblock"):
            cc = [c for c in cells if c["v"] == v]
            up = [float(beta_dist.ppf(1 - 0.05 / 45, c["unsafe"] + 1, REPS - c["unsafe"])) for c in cc]
            row[v] = dict(unsafe=sum(c["unsafe"] for c in cc) / REPS, max=max(c["unsafe"] for c in cc) / REPS,
                          max_upper=max(up), rej=sum(c["rej"] for c in cc) / REPS,
                          est_above=sum(c["unsafe"] / REPS > .05 for c in cc),
                          upper_above=sum(u > .05 for u in up),
                          worst=max(cc, key=lambda c: c["unsafe"]))
        print(json.dumps(row), flush=True)
        res.append(row)
    need = {g: next(m for m in range(1, 200) if kcrit("exact_unsplit", 5, PMIN[g], m) <= m) for g in G}
    print("fewest independent blocks that can pass:", need)
    (HERE / "blocks_results.json").write_text(json.dumps(dict(rows=res, blocks_needed=need), indent=1))


if __name__ == "__main__":
    main()
