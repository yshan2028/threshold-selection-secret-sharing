# Availability-constrained threshold selection for secret sharing

This repository contains the code, the run records and the outputs behind
every table, figure and robustness result in the paper. One command reruns
the whole study and checks that the new outputs match `results/`.

## Quick start

Requires Docker and about 5 minutes (plus a few minutes and ~100 MB of
downloads the first time the image is built).

```sh
sh data/get_data.sh   # download the dataset (313 MB) and check its SHA-256
sh reproduce.sh       # rerun every step in the pinned image and compare with results/
```

The last line printed should start with `PASS`. Any changed value or missing
file prints `FAIL` and lists the differences.

## Check without rerunning

These need only Python 3.9+ and take a few seconds; neither needs the dataset.

```sh
python3 -m unittest discover -s tests   # unit and known-answer tests
python3 scripts/verify_outputs.py       # recompute key numbers from results/, ends with PASS
```

`verify_outputs.py` uses only the standard library. From the retained files
it recomputes the Table 2 counts and Wilson intervals and the per-cell
Newcombe intervals (45,000 held-out trials per seed), Table 3, the exact
checks behind Table S1 and the twelve-seed summary.
It also recomputes the context-free comparison in `results/context_free/`.

## Supplementary analyses (`supplementary/`)

Scripts and outputs behind the tie-breaking comparison (Table 4), the
serial-correlation study (Table 9), the within-request correlation results
(Fig. 6) and the runtime figures in the Discussion. They read the retained
files in `results/` and reuse `scripts/`; no dataset download is needed.

| Paper item | Script | Output |
|---|---|---|
| Table 4, collusion probabilities | `p1_variants.py` | `p1_results.json` |
| Fig. 6 and its text (exact) | `e2a_exact.py` | `e2a_exact_results.json` |
| Fig. 6 Monte Carlo check, Table 9 | `run_e2ab.py` (NumPy) | `e2ab_results.json`, `run_e2ab.log` |
| Runtime per decision, sharing, reconstruction | `run_timing.py OUT.json` | `timing_results.json` |

The recorded runs used Python 3.12 on arm64 (NumPy 1.26.4 for `run_e2ab.py`),
outside the Docker image. Rerunning `p1_variants.py`, `e2a_exact.py` and
`run_e2ab.py` reproduces the stored outputs exactly
(`e2ab_results_rerun_2026-12-03.json`, Python 3.12.9, NumPy 1.26.4). Timings
depend on the machine and are not expected to match.

```sh
cd supplementary
python3 p1_variants.py
python3 e2a_exact.py
python3 run_e2ab.py          # needs numpy
python3 run_timing.py timing.json
```

## Local multi-process preflight (separate evidence)

The supplementary local harness runs actual Shamir collection/reconstruction
over loopback TCP with distinct custodian processes, timeouts, omissions,
invalid shares, identity errors and an actual process exit/restart. It does not
change `results/` or require the purchase dataset. Python 3.12, standard library:

```sh
python3 scripts/run_local_nodes.py \
  --config config/local_nodes_preflight.json \
  --output-dir runs/local-nodes-20261116-a
python3 scripts/check_local_nodes.py runs/local-nodes-20261116-a
```

Use a **new** output directory for every run. Exact timing and completion counts
may vary with same-host scheduling; the artifact checker replays the observed
run rather than requiring identical timing. Runtime is several minutes.

Read [the protocol](docs/local_nodes_protocol.md) before interpreting results.
The TrustTrade arm is explicitly the Eq. (12) fallback with matched policy
minima and synthetic risks, not complete APCS. Published weights are retained;
the full objective refuses absent deployment cost maps. No cloud rental,
production validation or inference from independent machine failures is claimed.
The frozen-study reproduction commands above remain unchanged.

## Multi-Host Pilot Preparation

The separate SSH runner uses pinned host keys and loopback-only share services.
Its default command only validates configuration and makes no connections:

```sh
python3 scripts/run_cloud_pilot.py
```

Read [cloud/README.md](cloud/README.md) for the source ZIP, five-container
localhost SSH rehearsal, deployment steps, proposed pilot and budget template.
Local rehearsal is not a cloud experiment. Remote targets, provider/region,
budget and execution still require separate authorization; formal-study design
and the complete APCS comparison remain unresolved.

## Paper item → output file

| Paper item | Output file |
|---|---|
| Table 2 (selected thresholds, held-out completion) | `results/heldout/seed20260928/context_cells.csv` |
| Table 3 (exact requirement check) | `results/exact_check.txt` |
| Table 4 (matched completion) | `results/heldout/seed20260928/pooled_nq.csv`; coverage from `results/primary/seed20260928/summary.csv` |
| Figure 1, Figure 2 | `results/figures/fig1_heldout_completion.*`, `fig2_fixed_minus_tmin.*` |
| Section 5.2 and 6 post hoc checks (oracle, Clopper-Pearson, q margin, correlated responses, t_min fractions) | `results/independent_checks.txt` |
| Section 6, second seed | `results/*/seed20261010/`, `results/seed_comparison/` |
| Section 6, twelve further seeds | `results_seeds/summary.csv` (per seed: `results_seeds/seed<N>/`) |
| Table S1, Figure S1 | `results/sensitivity/seed20260928/`, `results/figures/figS1_sensitivity.*` |
| Table S2 (parameters) | constants at the top of `scripts/threshold_rule.py` |
| All tables above in one readable file | `results/tables.md` |
| Supplementary: exact operating characteristics under repeated calibration; context-free baseline | `results/operating_characteristics/`, `results/context_free/` (`summary.md`; criteria fixed in advance in `docs/preregistered_expectations.md`) |

Rerun figures use STIXGeneral (shipped with Matplotlib); the paper prints the
same data in Times New Roman. To draw that font (needs Matplotlib and a folder
with `Times New Roman*.ttf`, e.g. `/System/Library/Fonts/Supplemental` on macOS):

```sh
FIG_FONT="Times New Roman" FONT_DIR=<folder> python3 scripts/figures.py --output-dir figures_tnr \
  --heldout-dir results/heldout/seed20260928 --sensitivity-dir results/sensitivity/seed20260928
```

## Layout

```
data/            get_data.sh and manifest.json (source, checksums, date window)
scripts/         threshold_rule.py (shared code) and one script per step
tests/           unit and known-answer tests
results/         retained outputs for the two main seeds
results_seeds/   retained outputs for the twelve further seeds
docs/            reproduction.md (comparison, timing, fonts, network); preregistered_expectations.md
reproduce.sh     rerun everything and compare with results/
reproduce_seeds.sh   optional: rerun the twelve further seeds (about 20 min)
Dockerfile, requirements-lock.txt   pinned environment
```

The steps in `reproduce.sh`, per seed: `primary_run.py` (calibration and 30
held-out blocks) → `fixed_baselines.py` → `heldout_trials.py` (1,000 blocks)
→ `heldout_tables.py` → `sensitivity.py`; then `figures.py`, `exact_check.py`,
`independent_checks.py`, `compare_seeds.py` and `make_tables.py`.
Last, `operating_characteristics.py` and `context_free_baseline.py` (about 5 s).

## Requirements

Docker. To run without Docker, use Python 3.12 with the packages in
`requirements-lock.txt` and `sh reproduce.sh --native`
(see [docs/reproduction.md](docs/reproduction.md)).

## License

Code: MIT (see `LICENSE`); result files and documentation: CC BY 4.0.
Data: Open E-Commerce 1.0, Harvard Dataverse, doi:10.7910/DVN/YGLYDY, CC0 1.0;
the data file is downloaded by `data/get_data.sh`, not included.
