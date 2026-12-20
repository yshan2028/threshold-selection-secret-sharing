# Reproduction details

## What `reproduce.sh` writes

- `rerun/`: all outputs, in the same layout as `results/`.
- `rerun_checks/`: `unit_tests.txt`, `verify.txt` and
  `verification_receipt.json` (output of `scripts/verify_outputs.py` on
  `rerun/`), `compare.txt` and `comparison.json` (one entry per file), and
  `timings.txt`.

The script exits with code 0 and prints `PASS` only if every file in
`results/` has a matching file in `rerun/` and no file is extra or missing.

## How files are compared (`scripts/compare_outputs.py`)

- CSV and JSON: value by value, relative tolerance 1e-12. Every field takes
  part (thresholds, success counts, calibration counts, bounds, seeds, policy
  label) except the fields listed in `ALLOWED`: run time, Python/NumPy
  version, platform, command line, the output folder name, and the SHA-256
  of output files that are themselves compared value by value.
- Text files: byte-identical, except the first line of
  `independent_checks.txt`, which records the Python, SciPy and statsmodels
  versions.
- PNG figures: same size and at most 1 intensity level (of 255) difference
  per channel. Docker reruns give identical pixels; the tolerance covers
  anti-aliasing differences on other platforms. PDF and TIFF figures:
  presence only, because they embed font and file metadata; their content is
  covered by the PNG files and `figures/fig2_data.csv`.
- `run_info.json` records the run date and mode and is checked for presence.

`scripts/verify_outputs.py` also checks that every `run_record.json` names the
SHA-256 of the current `threshold_rule.py` and step script, so the retained
results are tied to this version of the code. After editing a script, rerun
the pipeline before checking `results/`.

## Running without Docker

```sh
python3 -m venv .venv && .venv/bin/pip install --no-deps -r requirements-lock.txt
PYTHON=.venv/bin/python sh reproduce.sh --native
```

Use Python 3.12. The simulation, calibration, decisions and all intervals
except the pooled bootstrap use only the Python standard library and do not
depend on the package versions. On macOS the last binary digit of a few Wilson
bounds can differ from the Linux image (largest difference seen: 1.3e-14),
and 56 anti-aliased pixels of one figure differ by one intensity level; both
are within the comparison tolerances.

## Seeds

Base seeds 20260928 (primary) and 20261010 (second seed). All other seeds
are derived from the base seed by fixed arithmetic (`calibration_seed`,
`heldout_seed`, `bootstrap_seed` in `scripts/threshold_rule.py`). The twelve
further seeds (30000000, 40000000, ..., 140000000, in
`results_seeds/seeds.txt`) are spaced so that their random streams do not
overlap. `reproduce_seeds.sh` reruns them and compares every
`context_cells.csv`, `decisions.csv` and `summary.csv` byte for byte. The
45,000-row trial files of these seeds are not kept; they are regenerated.

## Time

Measured with Docker 29.9.2 on a 12-core arm64 machine (16 GB):

| Step | Seconds |
|---|---|
| first image build (base image and packages, about 100 MB) | 96 |
| unit tests | 2 |
| seed 20260928 / seed 20261010 | 91 / 81 |
| figures and tables | 7 |
| supplementary analyses (`operating_characteristics.py`, `context_free_baseline.py`) | 5 |
| verification and comparison | 2 |

Total about 3 minutes once the image is built. `reproduce_seeds.sh` takes
about 17 minutes. Native runs are faster (about 80 s for `reproduce.sh`).

## Fonts

The figures in `results/figures/` use STIXGeneral, a Times-like font that
ships inside the Matplotlib wheel, so reruns in the image give identical
pixels. The figures printed in the paper use Times New Roman and are drawn
from the same data with

```sh
FIG_FONT="Times New Roman" FONT_DIR=<folder with the .ttf files> python3 scripts/figures.py ...
```

with the same arguments as in `reproduce.sh` (see `README.md`). `FONT_DIR`
must contain files named `Times New Roman*.ttf`; the script stops with an
error if the font is not found, so a figure is never drawn in a fallback font.

## Supplementary analyses

`operating_characteristics.py` computes the exact distribution of each
decision over repeated calibration with the standard library; its
Clopper-Pearson bounds use SciPy and its Monte Carlo cross-check uses NumPy's
default generator (PCG64) with the seed sequence recorded in
`run_record.json`. A native run with NumPy 1.26.4 and SciPy 1.15.1 on macOS
matched the image's output within the comparison tolerances.
`context_free_baseline.py` uses the standard library only; it re-derives the
calibration counts from the same seeded streams and stops if the re-derived
decisions differ from the stored ones. Both scripts write `criteria.json`,
which states for each criterion in `docs/preregistered_expectations.md`
whether it held.

## Network problems

- PyPI blocked: build from a mirror or a folder of wheels, e.g.
  `DOCKER_BUILD_ARGS="--build-arg PIP_INDEX_URL=https://<mirror>/simple" sh reproduce.sh`.
- Certificate or host-name error during `get_data.sh` (e.g. `curl: (60)`):
  usually a local DNS or proxy problem. Try another network or set
  `HTTPS_PROXY`; do not turn off certificate checking.
- Manual download: open https://doi.org/10.7910/DVN/YGLYDY, download
  `amazon-purchases.csv`, save it as `data/amazon-purchases.csv` and run
  `sh data/get_data.sh`, which then only checks the SHA-256.

## Dataset screen (Section 4.1)

`scripts/screen_dataset.py --screening-date YYYY-MM-DD` streams the file from
Dataverse, checks its MD5 and prints the row, date and respondent counts. It
needs network access and is not part of `reproduce.sh`.
