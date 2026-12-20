# Availability-constrained threshold selection for secret sharing

Code, run records and outputs behind every table and figure in the paper.

## Quick start

Requires Docker and about 5 minutes (plus ~100 MB of downloads the first time
the image is built).

```sh
sh data/get_data.sh   # download the dataset (313 MB) and check its SHA-256
sh reproduce.sh       # rerun the main study and compare with results/
```

The last line printed should start with `PASS`. Any changed value or missing
file prints `FAIL` and lists the differences. Without Docker, use Python 3.12
with `requirements-lock.txt` and `sh reproduce.sh --native`
(see [docs/reproduction.md](docs/reproduction.md)).

## Check without rerunning

Python 3.9+, a few seconds, no dataset needed:

```sh
python3 -m unittest discover -s tests   # unit and known-answer tests
python3 scripts/verify_outputs.py       # recompute key numbers from results/, ends with PASS
```

## Paper item → code and output

| Paper item | Script | Output |
|---|---|---|
| Table 2 | `scripts/primary_run.py`, `heldout_trials.py` | `results/heldout/seed20260928/context_cells.csv` |
| Table 3 | `scripts/exact_check.py` | `results/exact_check.txt` |
| Table 4 | `supplementary/revision1/exact_analyses.py` | `supplementary/revision1/exact_results.json` |
| Table 5 | `supplementary/p1_variants.py` | `supplementary/p1_results.json` |
| Table 6 | `scripts/fixed_baselines.py`, `heldout_trials.py` | `results/heldout/seed20260928/pooled_nq.csv` |
| Table 7 | `scripts/context_free_baseline.py` | `results/context_free/` |
| Table 8 (cloud pilot) | `scripts/run_cloud_pilot.py` | `runs/cloud-aws-sydney-20261118-{a,b,c}/` |
| Table 9 | `supplementary/revision1/replay.py` | `supplementary/revision1/replay_results.json` |
| Table 10 | `scripts/sensitivity.py` | `results/sensitivity/seed20260928/` |
| Table 11 | `supplementary/revision1/blocks.py` | `supplementary/revision1/blocks_results.json` |
| Algorithm 1 (recommended setting) | `scripts/recommended_rule.py`; test in `tests/test_recommended_rule.py` | reproduces the stored decisions in `supplementary/revision1/recommended_results.json` |
| Fig. 2 | `scripts/figures.py` | `results/figures/fig1_heldout_completion.*` |
| Fig. 3 | `scripts/exact_check.py` | `results/exact_check.txt` |
| Fig. 4 | `scripts/operating_characteristics.py`, `supplementary/revision1/replay_recommended.py` | `results/operating_characteristics/boundary_stress.csv`, `supplementary/revision1/replay_recommended_results.json` |
| Fig. 5 | `supplementary/e2a_exact.py`, `run_e2ab.py` | `supplementary/e2a_exact_results.json`, `e2ab_results.json` |
| Recommended setting (unsplit exact test, t ≤ n − 1) | `supplementary/revision1/recommended.py` | `supplementary/revision1/recommended_results.json` |
| Section 7.1, fourteen seeds | `reproduce_seeds.sh`, `scripts/summarize_seeds.py` | `results/*/seed20261010/`, `results_seeds/summary.csv` |
| Section 8.2, run times | `supplementary/run_timing.py` | `supplementary/timing_results.json` (machine-dependent) |

The analyses in `supplementary/` read the retained files in `results/` and
need no dataset download; their run steps are in
[`supplementary/revision1/README.md`](supplementary/revision1/README.md).
All parameters and seed formulas are at the top of `scripts/threshold_rule.py`.

## Names in the code

| Paper | Code |
|---|---|
| Base setting (split Wilson bound, t ≤ n) | `reference` in `supplementary/revision1/`; `decision_for_context` in `scripts/threshold_rule.py` |
| Recommended setting (unsplit exact test, t ≤ n − 1) | `recommended`; `select_threshold` in `scripts/recommended_rule.py` |
| No cap (unsplit exact test, t ≤ n) | `unsplit only`, `max F, unsplit exact` |
| Tie-breaking rules (Table 5) | `supplementary/p1_variants.py` |
| Within-request correlation (Fig. 5): exact model, Monte Carlo check | `supplementary/e2a_exact.py`, `supplementary/run_e2ab.py` |
| Low, middle, high groups | `low`, `middle`, `high` |

## Main claims and how to check them

| Claim in the paper | Evidence | How to check |
|---|---|---|
| The rule returns a threshold in 42 of 45 cells, and every returned threshold meets both requirements (Sections 5.1, 5.2) | Tables 2 and 3 | `reproduce.sh`; or `verify_outputs.py` from the stored files |
| Exact testing lowers expected refusals from 2.86 to 2.37 per grid (Section 5.3) | Table 4 | `exact_analyses.py`, `recommended.py` |
| The recommended setting keeps missed deadlines at q = 80% at or below 1.03% (Section 5.5) | Table 6 | `recommended.py` |
| Choosing by group raises coverage by 13.56 points over the context-free baseline (Section 5.6) | Table 7 | `reproduce.sh` (`context_free_baseline.py`) |
| Thresholds, refusals and completions were identical across the three AWS runs (Section 6.1) | Table 8 | `check_cloud_pilot.py` on each run |
| The recommended setting completes at least 91.9% of accepted requests in every replayed scenario except a tenfold omission rise (Section 6.2) | Table 9 | `replay.py` |
| No requirement violation across 502 selections from 12 further seeds (Section 7.1) | `results_seeds/summary.csv` | `reproduce_seeds.sh` |
| Results under correlated responses and serial correlation (Sections 7.3 and 7.5) | Fig. 5, Table 11 | `e2a_exact.py`, `run_e2ab.py`, `blocks.py` |

**What counts as a match.** `reproduce.sh` accepts a CSV or JSON value if it
differs by at most 1e-12 (relative) and a PNG pixel if it differs by at most
one intensity level; text files must match exactly
([docs/reproduction.md](docs/reproduction.md)). All random draws use fixed
seeds, so a rerun with the pinned versions gives the same numbers, not just
close ones. On 20 December 2026 every script in `supplementary/` was rerun
with Python 3.12 on x86_64 Linux, once with the package versions of the
Docker image (`requirements-lock.txt`) and once with NumPy 1.26.4 and SciPy
1.14.1. Both matched the stored outputs exactly, except fields that record run
time or machine name. One environment is therefore enough for the whole paper.
The cloud runs cannot be repeated exactly because network timing differs;
the checker recomputes every decision and outcome from the stored records.

## Run time and hardware

No GPU is needed. Measured times:

| Step | Time | Machine |
|---|---|---|
| `tests/` and `verify_outputs.py` (quick check, no dataset) | a few seconds | any |
| `check_cloud_pilot.py`, one run | under 1 s | any |
| `reproduce.sh` (Tables 2, 3, 6, 7, 10; Figs. 2 and 3) | about 3 min, plus about 1.5 min to build the image once | 12-core arm64, 16 GB, Docker |
| `reproduce_seeds.sh` (12 further seeds) | about 17 min | same |
| `supplementary/revision1/replay.py` (Table 9) | about 3.5 min | 4-core x86_64, 16 GB |
| `supplementary/revision1/blocks.py` (Table 11) | about 75 s | same |
| `supplementary/run_e2ab.py` (Fig. 5 Monte Carlo check) | about 35 s | same |
| each other script in `supplementary/` | under 10 s | same |

## Cloud pilot records

`runs/cloud-aws-sydney-20261118-{a,b,c}` hold the three AWS runs of Table 8.
Public IP addresses were replaced with documentation addresses
(`runs/REDACTION.md`). To recompute every decision and outcome from the
records:

```sh
python3 scripts/check_cloud_pilot.py runs/cloud-aws-sydney-20261118-a
```

The checkers (`check_cloud_pilot.py` here, `check_local_nodes.py` for the ten
TCP runs of Table 9) also confirm that the code and result files present at
run time are unchanged. For this reason the cloud scripts, `cloud/`,
`docs/local_nodes_protocol.md` and two extra figures from `figures.py`
(`fig2_fixed_minus_tmin.*`, `figS1_sensitivity.*`, not in the paper) are kept
exactly as they were when the runs were made. Deployment
steps are in [cloud/README.md](cloud/README.md).

## Layout

```
scripts/         threshold_rule.py (shared code, base setting), recommended_rule.py (Algorithm 1) and one script per step
supplementary/   analyses added after the first runs; revision1/ holds the revision analyses
results/         retained outputs for the two main seeds
results_seeds/   retained outputs for the twelve further seeds
runs/            cloud pilot records
cloud/           cloud pilot configuration and protocol
tests/           unit and known-answer tests
data/            get_data.sh and manifest.json (source, checksums, date window)
docs/            reproduction.md (comparison rules, timing, fonts, network)
```

## License

Code: MIT (see `LICENSE`); result files and documentation: CC BY 4.0.
Data: Open E-Commerce 1.0, Harvard Dataverse, doi:10.7910/DVN/YGLYDY, CC0 1.0;
the data file is downloaded by `data/get_data.sh`, not included.
