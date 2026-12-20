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
checks behind Table 10 and the twelve-seed summary.
It also recomputes the context-free comparison (Table 7) in `results/context_free/`.

## Supplementary analyses (`supplementary/`)

Scripts and outputs behind the tie-breaking comparison (Table 5), the
within-request correlation results (Fig. 5) and the sharing and reconstruction
times in the Discussion. The exact tests (Table 4), the serial-correlation study
(Table 11) and the schedule replay (Table 9) are in
[`supplementary/revision1/`](supplementary/revision1/README.md). They read the retained
files in `results/` and reuse `scripts/`; no dataset download is needed.

| Paper item | Script | Output |
|---|---|---|
| Table 5, collusion probabilities | `p1_variants.py` | `p1_results.json` |
| Fig. 5 and its text (exact) | `e2a_exact.py` | `e2a_exact_results.json` |
| Fig. 5 Monte Carlo check | `run_e2ab.py` (NumPy) | `e2ab_results.json`, `run_e2ab.log` |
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

## Cloud pilot records (`runs/`)

`runs/cloud-aws-sydney-20261118-{a,b,c}` are the three cloud runs of Table 8.
Network addresses were redacted (`runs/REDACTION.md`).

| File | Content |
|---|---|
| `calibration.jsonl` | valid-share count of each of the 128 calibration requests, per cycle and scenario |
| `decisions.jsonl` | threshold or refusal for each group and method |
| `outcomes.jsonl` | matched held-out outcome per request, group, and method, with completion time in ms |
| `node_events.jsonl` | response class and elapsed time of each custodian (numbered 1 to 5) |
| `provenance.json`, `run_status.json` | code hashes, start and finish times (UTC) |

```sh
python3 scripts/check_cloud_pilot.py runs/cloud-aws-sydney-20261118-a   # recompute every decision and outcome
```

The TrustTrade arm in these runs is its closed-form Eq. (12) with matched policy
minima. Deployment steps are in [cloud/README.md](cloud/README.md), and the run
protocol is in [cloud/protocol.md](cloud/protocol.md). The harness also runs on
one machine over loopback TCP with Python 3.12 and no further packages:

```sh
python3 scripts/run_local_nodes.py --config config/local_nodes_preflight.json --output-dir runs/my-run
python3 scripts/check_local_nodes.py runs/my-run
```

## Data preparation and seeds

`scripts/threshold_rule.py` holds the whole recipe: the date window, the
respondent split (identifiers sorted, first 70% to calibration), the tertiles
(linear interpolation; a value equal to a tertile goes to the lower group), and
the stream seeds.

| Stream | Seed |
|---|---|
| Calibration log | `base + 1,000,000 + 10,000 n + q%` |
| Held-out trials | `base + 2,000,000 + 10,000 n + 100 q% + 10 run + group index` |
| Bootstrap | `base + 3,000,000 + 10,000 n + q%` |

Base seeds are 20260928 (primary), 20261010 (second), and those in
`results_seeds/seeds.txt`. The correlated-response generators are in
`supplementary/e2a_exact.py`, `supplementary/run_e2ab.py`, and
`supplementary/revision1/blocks.py`.

## Paper item → output file

| Paper item | Output file |
|---|---|
| Table 2 (selected thresholds and held-out completions) | `results/heldout/seed20260928/context_cells.csv`; recommended setting in `supplementary/revision1/recommended_results.json` |
| Table 3 (exact policy check) | `results/exact_check.txt`; recommended setting in `supplementary/revision1/recommended_results.json` |
| Table 4 (calibration rules) | `supplementary/revision1/exact_results.json`; first version in `results/operating_characteristics/` |
| Table 5 (tie-breaking rules) | `supplementary/p1_results.json`; recommended setting in `supplementary/revision1/recommended_results.json` |
| Table 6 (matched completion) | `results/heldout/seed20260928/pooled_nq.csv`; coverage from `results/primary/seed20260928/summary.csv`; recommended setting in `supplementary/revision1/recommended_results.json` |
| Table 7 (context-free baseline) | `results/context_free/` |
| Table 8 (cloud pilot) | `runs/cloud-aws-sydney-20261118-{a,b,c}/` |
| Table 9 (replayed schedules) | `supplementary/revision1/replay_results.json` |
| Table 10 (one-factor sensitivity) | `results/sensitivity/seed20260928/` |
| Table 11 (serial correlation) | `supplementary/revision1/blocks_results.json` |
| Fig. 2 | `results/figures/fig1_heldout_completion.*` (`fig2_fixed_minus_tmin.*` is no longer used in the paper) |
| Fig. 5 (within-request correlation) | `supplementary/e2a_exact_results.json`, `supplementary/e2ab_results.json` |
| Sections 5.2 and 7, exact-model checks | `results/independent_checks.txt` |
| Section 7.1, second seed | `results/*/seed20261010/`, `results/seed_comparison/` |
| Section 7.1, twelve further seeds | `results_seeds/summary.csv` (per seed: `results_seeds/seed<N>/`) |
| Study parameters | constants at the top of `scripts/threshold_rule.py` |
| Simulation tables in one readable file | `results/tables.md` |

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
supplementary/   added analyses; revision1/ holds Tables 4, 9 and 11
runs/            cloud pilot and local run records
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
