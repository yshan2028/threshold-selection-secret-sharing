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
| Table 3, Fig. 3 | `scripts/exact_check.py` | `results/exact_check.txt` |
| Table 4 | `supplementary/revision1/exact_analyses.py` | `supplementary/revision1/exact_results.json` |
| Table 5 (tie-breaking rules) | `supplementary/p1_variants.py` | `supplementary/p1_results.json` |
| Table 6 | `scripts/fixed_baselines.py`, `heldout_trials.py` | `results/heldout/seed20260928/pooled_nq.csv` |
| Table 7 | `scripts/context_free_baseline.py` | `results/context_free/` |
| Table 8 (cloud pilot) | `scripts/run_cloud_pilot.py` | `runs/cloud-aws-sydney-20261118-{a,b,c}/` |
| Table 9 | `supplementary/revision1/replay.py` | `supplementary/revision1/replay_results.json` |
| Table 10 | `scripts/sensitivity.py` | `results/sensitivity/seed20260928/` |
| Table 11 | `supplementary/revision1/blocks.py` | `supplementary/revision1/blocks_results.json` |
| Algorithm 1 | `scripts/recommended_rule.py` (`select_threshold`), tested in `tests/test_recommended_rule.py` | same decisions as `supplementary/revision1/recommended_results.json` |
| Recommended setting in Tables 2, 3, 5, 6, 8 | `supplementary/revision1/recommended.py` | `supplementary/revision1/recommended_results.json` |
| Fig. 2 | `scripts/figures.py` | `results/figures/fig1_heldout_completion.*` |
| Fig. 4 | `scripts/operating_characteristics.py`, `supplementary/revision1/replay_recommended.py` | `results/operating_characteristics/boundary_stress.csv`, `supplementary/revision1/replay_recommended_results.json` |
| Fig. 5 (correlated responses: exact model, Monte Carlo check) | `supplementary/e2a_exact.py`, `run_e2ab.py` | `supplementary/e2a_exact_results.json`, `e2ab_results.json` |
| Section 7.1, fourteen seeds | `reproduce_seeds.sh`, `scripts/summarize_seeds.py` | `results/*/seed20261010/`, `results_seeds/summary.csv` |
| Section 8.2, run times | `supplementary/run_timing.py` | `supplementary/timing_results.json` (machine-dependent) |

Names: the paper's base setting (split Wilson bound, t ≤ n) is `reference`
in `supplementary/revision1/` and `decision_for_context` in
`scripts/threshold_rule.py`; the recommended setting (unsplit exact test,
t ≤ n − 1) is `recommended`; the same test without the cap is `unsplit only`
or `max F, unsplit exact`. The analyses in `supplementary/` read the stored
files in `results/` and need no dataset download; their run steps are in
[`supplementary/revision1/README.md`](supplementary/revision1/README.md).
All parameters and seed formulas are at the top of `scripts/threshold_rule.py`.

## Main claims and how to check them

| Claim (section) | Check |
|---|---|
| 42 of 45 cells get a threshold, and every one meets both requirements (5.1, 5.2) | `reproduce.sh`, or `verify_outputs.py` on the stored files |
| Exact testing lowers expected refusals from 2.86 to 2.37 (5.3) | `exact_analyses.py`, `recommended.py` |
| Missed deadlines at q = 80% stay at or below 1.03% (5.5) | `recommended.py` |
| Choosing by group adds 13.56 points of coverage (5.6) | `context_free_baseline.py` via `reproduce.sh` |
| The three AWS runs agree on every decision and outcome (6.1) | `check_cloud_pilot.py` on each run |
| At least 91.9% of accepted requests complete in every replayed scenario except a tenfold omission rise (6.2) | `replay.py` |
| No violation in 502 selections from 12 further seeds (7.1) | `reproduce_seeds.sh` |
| Correlated and serially correlated responses (7.3, 7.5) | `e2a_exact.py`, `run_e2ab.py`, `blocks.py` |

**What counts as a match.** `reproduce.sh` accepts a CSV or JSON value if it
differs by at most 1e-12 (relative) and a PNG pixel if it differs by at most
one intensity level; text files must match exactly
([docs/reproduction.md](docs/reproduction.md)). All random draws use fixed
seeds. On 20 December 2026 every script in `supplementary/revision1/` was
rerun on x86_64 Linux with the package versions of the Docker image
(`requirements-lock.txt`). Every printed result and every integer was
identical; stored decimals differed by at most 5e-14 (relative) in the last
digits, which no number in the paper shows. The cloud runs cannot be repeated
exactly because network timing differs; the checker recomputes every decision
and outcome from the stored records.

## Run time and hardware

No GPU is needed. The quick check takes a few seconds and `check_cloud_pilot.py`
under 1 s per run. `reproduce.sh` takes about 3 min (plus 1.5 min to build the
image once) and `reproduce_seeds.sh` about 17 min on a 12-core arm64 machine
with 16 GB. On a 4-core x86_64 machine with 16 GB, `replay.py` takes about
3.5 min, `blocks.py` about 75 s, `run_e2ab.py` about 35 s, and every other
script in `supplementary/` under 10 s.

## Cloud pilot records

`runs/cloud-aws-sydney-20261118-{a,b,c}` hold the three AWS runs of Table 8.
Public IP addresses were replaced with documentation addresses
(`runs/REDACTION.md`). To recompute every decision and outcome from the
records:

```sh
python3 scripts/check_cloud_pilot.py runs/cloud-aws-sydney-20261118-a
```

The checkers (`check_cloud_pilot.py`, and `check_local_nodes.py` for the ten
TCP runs of Table 9) also confirm that the code and result files used at run
time are unchanged. This is why the cloud scripts, `cloud/`,
`docs/local_nodes_protocol.md` and two figures not used in the paper
(`fig2_fixed_minus_tmin.*`, `figS1_sensitivity.*`) are kept as they were.
Deployment steps are in [cloud/README.md](cloud/README.md).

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
