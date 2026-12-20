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
scripts/         threshold_rule.py (shared code) and one script per step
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
