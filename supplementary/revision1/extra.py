"""Ranges quoted in the revision text, from the stored results; no new design choices."""
import csv
import json
from collections import Counter

from common import G, HERE, NS, PMIN, QS, REPO, binom, completion, kcrit, oc, rate, tr
from exact_analyses import law, total

exact_results = json.loads((HERE / "exact_results.json").read_text())
replay = json.loads((HERE / "replay_results.json").read_text())["results"]

# optimizer on the 45-cell grid (Section 6.2): misses, unanimous choices, single candidates
grid = exact_results["G"]["grid"]
for risk_map in ("0/0.5/1", "0/0.25/0.5", "0/0/0"):
    rows = [r for r in grid if r["map"] == risk_map]
    miss = [r["miss"] for r in rows]
    full = [r["full"] for r in rows]
    print(risk_map, "miss", min(miss), max(miss), Counter(miss),
          "full", min(full), max(full), "single", rows[0]["single"])


def half_width(ci):
    return 100 * (ci[1] - ci[0]) / 2 if ci else 0


print("max half width offered", max((half_width(x["offered_ci"]), k) for k, x in replay.items()),
      "accepted", max((half_width(x["accepted_ci"]), k) for k, x in replay.items()),
      "paired", max((half_width(x.get("paired_ci")), k) for k, x in replay.items()))
for key, x in replay.items():
    shown = ("omission|low", "process_restart|low", "0.1|low", "omission|middle")
    if "w4" in key and any(s in key for s in shown):
        print(key, round(x["offered"], 3), x["mean_t"])

# unsplit exact test on every stored seed
folders = {p.name: p for p in (REPO / "results/heldout").glob("seed*")}
folders.update({p.name: p for p in (REPO / "results_seeds").glob("seed*") if p.is_dir()})
tot = Counter()
for name, folder in sorted(folders.items()):
    seed = int(name[4:])
    stored = {(int(r["n"]), int(r["q_pct"]), r["context"]):
              int(r["selected_threshold"]) if r["selected_threshold"] else None
              for r in csv.DictReader(open(folder / "decisions.csv"))}
    for n in NS:
        for q in QS:
            log = tr.calibration_counts(n, q / 100, seed)
            P = completion(n, rate(q))
            for g in G:
                k = kcrit("exact_unsplit", n, PMIN[g], 1000)
                passing = [t for t in range(oc.t_min_int(g, n), n + 1) if sum(a >= t for a in log) >= k]
                t = max(passing) if passing else None
                split = stored[n, q, g]
                oracle = oc.oracle_threshold(P, oc.t_min_int(g, n), PMIN[g])
                tot["cells"] += 1
                tot["changed"] += t != split
                tot["sel_split"] += split is not None
                tot["sel_unsplit"] += t is not None
                tot["unsafe"] += t is not None and P[t] < PMIN[g]
                tot["eq_split"] += split == oracle
                tot["eq_unsplit"] += t == oracle
print(len(folders), dict(tot))

# capped rule on the 45-cell grid
for rule in ("wilson_split", "exact_unsplit"):
    rows = [law(completion(n, rate(q)), completion(n, rate(q)), n, g, rule, 1000, cap=n - 1)
            for n in NS for q in QS for g in G]
    print("cap", rule, total(rows))
print("collusion 5of5,4of5,3of5", [float(binom.sf(t - 1, 5, .2)) for t in (5, 4, 3, 2)])
print("P at .02", completion(5, .98), ".05", completion(5, .95),
      ".1", completion(5, .9), ".2", completion(5, .8))
