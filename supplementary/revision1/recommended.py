"""Recommended setting (unsplit exact test, t <= n - 1) next to the reference setting (split Wilson,
t <= n) on the stored logs, held-out trials, further seeds and cloud pilot records.
No new logs or trials; only bootstrap resamples. Writes recommended_results.json."""
import csv
import json
from collections import defaultdict
from common import G, HERE, NS, PMIN, QS, REPO, binom, completion, kcrit, np, oc, rate, tr

BOOT = 2000
CELLS = [(n, q, g) for n in NS for q in QS for g in G]
K = {(n, g, r): kcrit(r, n, PMIN[g], 1000) for n in NS for g in G for r in ("wilson_split", "exact_unsplit")}
SETTINGS = {"reference": ("wilson_split", False), "unsplit only": ("exact_unsplit", False),
            "cap only": ("wilson_split", True), "recommended": ("exact_unsplit", True)}
P = {(n, q): completion(n, rate(q)) for n in NS for q in QS}


def decide(seed, name):
    rule, capped = SETTINGS[name]
    out = {}
    for n in NS:
        for q in QS:
            c = np.asarray(tr.calibration_counts(n, q / 100, seed))
            assert len(c) == 1000
            for g in G:
                top = n - 1 if capped else n
                ts = [t for t in range(oc.t_min_int(g, n), top + 1) if (c >= t).sum() >= K[n, g, rule]]
                out[n, q, g] = max(ts) if ts else None
    return out


def exact(d):
    s = {c: t for c, t in d.items() if t}
    orc = {c: max([t for t in range(oc.t_min_int(c[2], c[0]), c[0] + 1) if P[c[:2]][t] >= PMIN[c[2]]],
                  default=None) for c in d}
    coll = {c: float(binom.sf(t - 1, c[0], .2)) for c, t in s.items()}   # collusion success at 20% corrupted
    low = [v for c, v in coll.items() if c[2] == "low"]
    return dict(selected=len(s), rejected=45 - len(s),
                unsafe=sum(P[c[:2]][t] < PMIN[c[2]] for c, t in s.items()),
                oracle=sum(d[c] == orc[c] for c in d),
                unanimous=sum(t == c[0] for c, t in s.items()),
                tolerance=sum(c[0] - t for c, t in s.items()) / len(s),
                mean_P=sum(P[c[:2]][t] for c, t in s.items()) / len(s),
                inversions=sum(1 for n in NS for q in QS
                               if d[n, q, "low"] and d[n, q, "high"] and d[n, q, "low"] > d[n, q, "high"]),
                coll_max=max(coll.values()), coll_low=sum(low) / len(low))


def expected(name):
    """Exact expectation over repeated calibration, m = 1,000."""
    rule, capped = SETTINGS[name]
    unsafe = worst = rej = 0.0
    for n, q, g in CELLS:
        tm, top, p = oc.t_min_int(g, n), n - capped, P[n, q]
        reach = {t: float(binom.sf(K[n, g, rule] - 1, 1000, p[t])) for t in range(tm, top + 1)}
        # candidates are nested, so P(selected >= t) = P(candidate t passes)
        u = max([reach[t] for t in reach if p[t] < PMIN[g]], default=0.0)
        unsafe += u
        worst = max(worst, u)
        rej += 1 - reach[tm]
    return dict(unsafe=unsafe, worst=worst, rejected=rej)


out = {"primary": {s: exact(decide(tr.BASE_SEED, s)) for s in SETTINGS},
       "expected": {s: expected(s) for s in SETTINGS}}
dec = {s: decide(tr.BASE_SEED, s) for s in SETTINGS}
out["thresholds"] = {s: {f"{n}|{q}|{g}": t for (n, q, g), t in d.items()} for s, d in dec.items()}

# held-out completion on the stored matched trials
cnt = defaultdict(list)
for r in csv.DictReader(open(REPO / "results/heldout/seed20260928/trials.csv")):
    cell = int(r["n"]), int(r["q_pct"]), r["context"]
    cnt[cell].append((int(r["run"]), int(r["response_count"]), int(r["selector_success"] or 0)))
held = {}
for c in CELLS:
    v = np.array([x[1] for x in sorted(cnt[c])])
    assert len(v) == 1000
    t0, t1 = dec["reference"][c], dec["recommended"][c]
    if t0:
        assert (v >= t0).sum() == sum(x[2] for x in cnt[c]), c
    held["|".join(map(str, c))] = dict(
        reference=int((v >= t0).sum()) if t0 else None,
        recommended=int((v >= t1).sum()) if t1 else None,
        wilson_low=tr.wilson_interval(int((v >= t1).sum()), 1000)[0] if t1 else None)
out["heldout"] = held
pooled = {}
stored = {(int(r["n"]), int(r["q_pct"])): r
          for r in csv.DictReader(open(REPO / "results/heldout/seed20260928/pooled_nq.csv"))}
rng = np.random.default_rng(np.random.SeedSequence([20261215, 3]))
for n in NS:
    for q in QS:
        gs = [g for g in G if dec["recommended"][n, q, g]]
        A = {g: np.array([x[1] for x in sorted(cnt[n, q, g])]) for g in gs}
        hit = lambda f: sum((A[g] >= f(g)).astype(int) for g in gs) / len(gs)
        rec, ref = hit(lambda g: dec["recommended"][n, q, g]), hit(lambda g: dec["reference"][n, q, g])
        f8 = hit(lambda g: (4 * n + 4) // 5)
        ix = rng.integers(0, 1000, (BOOT, 1000))
        d = rec - f8
        pooled[f"{n}|{q}"] = dict(rate=100 * rec.mean(), reference=100 * ref.mean(), diff08=100 * d.mean(),
                                  ci08=[100 * float(x) for x in np.percentile(d[ix].mean(1), (2.5, 97.5))])
        # same thresholds as the reference setting: keep the stored interval
        if all(dec["recommended"][n, q, g] == dec["reference"][n, q, g] for g in G):
            r = stored[n, q]
            assert abs(pooled[f"{n}|{q}"]["diff08"] - float(r["t_ceil08n_diff_pp"])) < 1e-9
            pooled[f"{n}|{q}"]["ci08"] = [float(r["t_ceil08n_boot_low_pp"]),
                                          float(r["t_ceil08n_boot_high_pp"])]
out["pooled"] = pooled

# the 14 stored seeds
seeds = [tr.BASE_SEED, 20261010] + [int(s) for s in (REPO / "results_seeds/seeds.txt").read_text().split()]
tot = {s: defaultdict(int) for s in SETTINGS}
for sd in seeds:
    for s in SETTINGS:
        e = exact(decide(sd, s))
        for k in ("selected", "unsafe", "oracle", "unanimous"): tot[s][k] += e[k]
out["seeds"] = {"n": len(seeds), **{s: dict(v) for s, v in tot.items()}}

# cloud pilot: thresholds recomputed from the recorded calibration counts, outcomes from recorded responses
pilot = {}
for x in "abc":
    run = REPO / f"runs/cloud-aws-sydney-20261118-{x}"
    cal = {}
    for line in open(run / "calibration.jsonl"):
        r = json.loads(line)
        cal[r["condition"]] = np.array(r["counts"])
    resp = {}
    for line in open(run / "outcomes.jsonl"):
        r = json.loads(line)
        resp[r["request"]] = (r["condition"], r["scenario"])
    valid = defaultdict(int)
    for line in open(run / "node_events.jsonl"):
        r = json.loads(line)
        if r["phase"] != "calibration":
            valid[r["request"]] += r["status"] == "valid"
    for s in SETTINGS:
        rule, capped = SETTINGS[s]
        for g in G:
            tm = oc.t_min_int(g, 5)
            for rq, (cond, sc) in resp.items():
                k = kcrit(rule, 5, PMIN[g], 128)
                ts = [t for t in range(tm, 6 - capped) if (cal[cond] >= t).sum() >= k]
                a = pilot.setdefault(f"{s}|{sc}|{g}", {}).setdefault(x, dict(t=[], rejected=0, completed=0))
                t = max(ts) if ts else None
                if t not in a["t"]: a["t"].append(t)
                a["rejected"] += t is None; a["completed"] += t is not None and valid[rq] >= t
for k, v in pilot.items():
    assert v["a"] == v["b"] == v["c"], k
out["pilot"] = {k: v["a"] for k, v in pilot.items()}
(HERE / "recommended_results.json").write_text(json.dumps(out, indent=1))
for s in SETTINGS:
    print(s, out["primary"][s], "\n   expected", out["expected"][s], "\n   seeds", out["seeds"][s])
print({k: (round(v["rate"], 2), round(v["reference"], 2), round(v["diff08"], 2), [round(i, 2) for i in v["ci08"]])
       for k, v in pooled.items()})
rec_held = {k: v["recommended"] for k, v in held.items() if v["recommended"] is not None}
low = [(k, c) for k, c in rec_held.items() if c < 1000 * PMIN[k.split("|")[2]] + 15]
print("held-out near target", low,
      "min per group", {g: min((c, k) for k, c in rec_held.items() if k.endswith(g)) for g in G})
for k, v in out["pilot"].items():
    if k.startswith(("reference", "recommended")):
        print(k, v)
