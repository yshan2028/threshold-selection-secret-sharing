"""Recommended setting against fixed t = 5 and t = 4 in the middle group at an omission rate of 0.20,
on the schedules of replay.py; and the boundary curve of the exact test in Fig. 4 (n = 5, p_min = 0.90).
Writes replay_recommended_results.json."""
import json

from common import G, HERE, PMIN, binom, kcrit, np
import replay as R

c = R.SCEN.index("omission")
rng = np.random.default_rng(np.random.SeedSequence([20261215, 2, c]))
cal = R.valid_counts(rng, "omission", R.M, "calibration", None)
held = R.valid_counts(rng, "omission", R.H, "heldout", None)
sel = R.pick(cal, "middle", "exact_unsplit", R.N - 1)
acc = sel > 0
done = (held >= np.where(acc, sel, 99)[:, None]).sum(1)
ix = np.random.default_rng(np.random.SeedSequence([20261215, 4])).integers(0, R.S, (R.BOOT, R.S))


def pct(x):
    return [100 * float(v) for v in np.percentile(x, (2.5, 97.5))]


out = dict(accepted_schedules=int(acc.sum()))
for f in (5, 4):
    d = done - (held >= f).sum(1)
    out[f"fixed {f}"] = dict(
        offered=100 * float(d.mean()) / R.H, offered_ci=pct(d[ix].mean(1) / R.H),
        accepted=100 * float(d[acc].sum()) / (acc.sum() * R.H),
        accepted_ci=pct((d * acc)[ix].sum(1) / (acc[ix].sum(1) * R.H)))
saved = json.loads((HERE / "replay_results.json").read_text())["results"]
saved = saved["omission|middle|cap n-1, unsplit exact"]
assert abs(saved["offered"] - done.mean() / R.H) < 1e-12 and abs(saved["accept"] - acc.mean()) < 1e-12

rules = ("wilson_unsplit", "exact_unsplit", "wilson_split", "exact_split")
out["boundary"] = {}
for r in rules:
    k = kcrit(r, 5, .90, 1000)
    out["boundary"][r] = dict(
        cutoff=int(k),
        curve={str(d): float(binom.sf(k - 1, 1000, .90 - d)) for d in (0, .005, .01, .02, .03)},
        at_target={g: float(binom.sf(kcrit(r, 5, PMIN[g], 1000) - 1, 1000, PMIN[g])) for g in G})
(HERE / "replay_recommended_results.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
