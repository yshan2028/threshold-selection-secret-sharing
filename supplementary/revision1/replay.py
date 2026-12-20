"""Analysis F and the pilot part of G (PLAN.md): schedule-level replay, n = 5."""
import json
import sys

from common import G, HERE, PMIN, REPO, completion, kcrit, np, oc
import local_nodes_comparators as tt
from exact_analyses import MAPS, avail_weights, optimizer

N, M, H, DEADLINE = 5, 128, 24, 200
S, BOOT = 2000, 2000
TMIN = {g: oc.t_min_int(g, N) for g in G}
SCEN = ("healthy", "omission", "slow", "burst", "invalid_share", "duplicate_identity", "process_restart")
SHIFT = (0.02, 0.05, 0.10, 0.20)


def validate():
    """Predict every custodian status and outcome of the AWS runs from the plan."""
    out = {}
    runs = [REPO / f"runs/cloud-aws-sydney-20261118-{x}" for x in "abc"]
    runs += sorted(p for p in (HERE / "tcp_runs").glob("seed-*") if (p / "summary.json").exists())
    for run in runs:
        load = lambda f: [json.loads(x) for x in open(run / f)]
        plan = {p["request"]: p for p in load("plan.jsonl")}

        def down(p):   # custodian 1 is stopped for held-out requests 8 to 11 of the restart scenario
            return p["scenario"] == "process_restart" and p["phase"] == "heldout" and 8 <= p["index"] < 12

        def ok(p, i):
            f = p["faults"][str(i)]
            return f["kind"] == "ok" and f["delay_ms"] <= DEADLINE and not (i == 1 and down(p))

        ev = load("node_events.jsonl")
        wrong = sum(e["valid"] != ok(plan[e["request"]], e["node"]) for e in ev)
        oc_ = load("outcomes.jsonl")
        predicted = [o["threshold"] is not None
                     and sum(ok(plan[o["request"]], i) for i in range(1, 6)) >= o["threshold"]
                     for o in oc_]
        w2 = sum(bool(o["completed"]) != p for o, p in zip(oc_, predicted))
        out[run.name] = dict(events=len(ev), status_mismatch=wrong, outcomes=len(oc_), outcome_mismatch=w2)
    return out


def valid_counts(rng, scen, size, phase, rate=None):
    """Number of valid shares for S schedules x size requests."""
    v = np.ones((S, size, N), bool)
    idx = np.arange(size)
    if scen == "omission":
        v &= rng.random(v.shape) >= (0.2 if rate is None else rate)
    elif scen == "slow":
        v &= rng.random(v.shape) >= 0.3
    elif scen == "burst":
        off = rng.integers(0, 8, (S, 1))
        hit = (idx[None, :] + off) % 8 < 2
        v[:, :, :3] &= ~hit[:, :, None]
    elif scen in ("invalid_share", "duplicate_identity"):
        off = rng.integers(0, 4, (S, 1))
        v[:, :, 0] &= (idx[None, :] + off) % 4 != 0
    elif scen == "process_restart" and phase == "heldout":
        start = rng.integers(0, size - 3, (S, 1))
        who = rng.integers(0, N, S)
        hit = (idx[None, :] >= start) & (idx[None, :] < start + 4)
        for i in range(N):
            v[who == i, :, i] &= ~hit[who == i]
    return v.sum(2)


def pick(counts, g, rule, cap=N):
    k = kcrit(rule, N, PMIN[g], M)
    sel = np.zeros(S, int)
    for t in range(TMIN[g], cap + 1):
        sel[(counts >= t).sum(1) >= k] = t
    return sel


def eq12(x, g):
    return tt.eq12(N, TMIN[g], tt.risk_score([x] * 5, [x] * 5), high=g == "high")


def summarise(sel, held, ref, ref_sel, rng):
    done = (held >= np.where(sel == 0, 99, sel)[:, None]).sum(1)
    acc = sel > 0
    both = acc & (ref_sel > 0)
    ix = rng.integers(0, S, (BOOT, S))
    def ci(num, den):
        d = den[ix].sum(1)
        r = np.divide(num[ix].sum(1), d, out=np.full(BOOT, np.nan), where=d > 0)
        return [float(x) for x in np.nanpercentile(r, (2.5, 97.5))] if den.sum() else None
    f = lambda num, den: None if den.sum() == 0 else float(num.sum() / den.sum())
    h = np.full(S, H)
    out = dict(accept=float(acc.mean()), offered=f(done, h), offered_ci=ci(done, h),
               accepted=f(done * acc, h * acc), accepted_ci=ci(done * acc, h * acc),
               mean_t=float(sel[acc].mean()) if acc.any() else None,
               full=float((sel == N).mean()))
    if ref is not None:
        out["joint"] = int(both.sum())
        out["paired"] = f((done - ref) * both, h * both)
        out["paired_ci"] = ci((done - ref) * both, h * both)
        out["paired_offered"] = f(done - ref, h)
        out["paired_offered_ci"] = ci(done - ref, h)
    return out, done


def run():
    res = {}
    cases = [(s, s, None, None) for s in SCEN] + [(f"shift 0.02->{r}", "omission", 0.02, r) for r in SHIFT]
    for c, (name, scen, rc, rh) in enumerate(cases):
        rng = np.random.default_rng(np.random.SeedSequence([20261215, 2, c]))
        cal, held = valid_counts(rng, scen, M, "calibration", rc), valid_counts(rng, scen, H, "heldout", rh)
        ah = cal.mean(1) / N
        for gi, g in enumerate(G):
            sel = {"max F, split Wilson": pick(cal, g, "wilson_split"),
                   "max F, unsplit exact": pick(cal, g, "exact_unsplit"),
                   "cap n-1, split Wilson": pick(cal, g, "wilson_split", N - 1),
                   "cap n-1, unsplit exact": pick(cal, g, "exact_unsplit", N - 1),
                   "fixed 4": np.full(S, 4), "fixed 5": np.full(S, 5),
                   "Eq. (12)": np.full(S, eq12((0, .5, 1)[gi], g)),
                   "Eq. (12), adjacent": np.full(S, {"low": 3, "middle": 4, "high": 5}[g])}
            for mp in MAPS:
                x = MAPS[mp][gi]
                rho = tt.risk_score([x] * 5, [x] * 5)
                cache = {}
                f = lambda a: cache.setdefault(a, optimizer(N, TMIN[g], rho, a, high=g == "high")[0])
                sel[f"optimizer, map {mp}"] = np.array([f(round(float(a), 4)) for a in ah])
                for w4 in (.45, .70):
                    lo = {}
                    f4 = lambda a: lo.setdefault(
                        a, optimizer(N, TMIN[g], rho, a, weights=avail_weights(w4), high=g == "high")[0])
                    sel[f"optimizer, map {mp}, w4={w4}"] = np.array([f4(round(float(a), 4)) for a in ah])
            ref = None
            br = np.random.default_rng(np.random.SeedSequence([20261215, 3, c, gi]))
            for r, s in sel.items():
                row, done = summarise(s, held, ref, sel["max F, split Wilson"], br)
                if ref is None:
                    ref = done
                if scen == "omission":
                    P = completion(N, 1 - (rh if rh is not None else .2))
                    row["admitted_below_target"] = float(np.mean([x > 0 and P[int(x)] < PMIN[g] for x in s]))
                res[f"{name}|{g}|{r}"] = row
    return res


def paired_omission():
    """The 24 jointly accepted middle-group requests of cycle 1 in the AWS runs."""
    run = REPO / "runs/cloud-aws-sydney-20261118-a"
    ev = [json.loads(x) for x in open(run / "node_events.jsonl")]
    out = {}
    for cyc in (0, 1):
        cnt = {}
        for e in ev:
            if e["condition"] == f"cycle{cyc}-n5-omission" and e["phase"] == "heldout":
                cnt[e["request"]] = cnt.get(e["request"], 0) + e["valid"]
        out[f"cycle{cyc}"] = {t: sum(v >= t for v in cnt.values()) for t in (2, 3, 4, 5)}
    return out


if __name__ == "__main__":
    v = validate()
    print(json.dumps(v, indent=0))
    print("omission, completions by threshold", paired_omission())
    if "--validate-only" in sys.argv:
        sys.exit()
    r = run()
    saved = dict(validation=v, omission_by_t=paired_omission(), schedules=S, results=r)
    (HERE / "replay_results.json").write_text(json.dumps(saved, indent=1))
    fm = lambda x: "--" if x is None else f"{100*x:.1f}"
    for k, x in r.items():
        if "w4" in k: continue
        ci = [fm(i) for i in x["accepted_ci"]] if x["accepted_ci"] else ""
        print(f"{k:58s} acc {fm(x['accept'])} off {fm(x['offered'])} acc'd {fm(x['accepted'])} {ci}"
              f" t {x['mean_t'] and round(x['mean_t'], 2)} full {fm(x['full'])}"
              f" pair {fm(x.get('paired'))} below {fm(x.get('admitted_below_target'))}")
