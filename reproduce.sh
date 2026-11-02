#!/bin/sh
# Rerun every step for both seeds and compare the new outputs with results/.
#
#   sh reproduce.sh            run in the pinned Docker image (recommended)
#   sh reproduce.sh --native   run with the local python3 (see requirements.txt)
#
# Writes rerun/ (same layout as results/) and rerun_checks/ (unit tests,
# verification, comparison, timings). Prints PASS and exits 0 only if every
# file matches. Details: docs/reproduction.md.
set -eu
cd "$(dirname "$0")"
IMG=threshold-selection
OUT=rerun
CHK=rerun_checks
PRIMARY=20260928
SECOND=20261010

if [ ! -f data/amazon-purchases.csv ]; then
  echo "FAIL: data/amazon-purchases.csv is missing; run sh data/get_data.sh" >&2
  exit 1
fi
rm -rf "$OUT" "$CHK"
mkdir -p "$OUT" "$CHK"
T0=$(date +%s)
LAST=$T0
mark() {
  NOW=$(date +%s)
  echo "$1 $((NOW - LAST)) s" >> "$CHK/timings.txt"
  LAST=$NOW
}

if [ "${1:-}" = "--native" ]; then
  MODE=native
  export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg OPENBLAS_NUM_THREADS=1
  RUN() { "${PYTHON:-python3}" "$@"; }
else
  MODE=docker
  docker build -q -t "$IMG" ${DOCKER_BUILD_ARGS:-} . > /dev/null
  RUN() { docker run --rm --network none -v "$PWD:/repo" -w /repo "$IMG" python "$@"; }
fi
mark setup

RUN -m unittest discover -s tests > "$CHK/unit_tests.txt" 2>&1 \
  || { cat "$CHK/unit_tests.txt"; exit 1; }
mark unit-tests

for SEED in $PRIMARY $SECOND; do
  P=$OUT/primary/seed$SEED
  B=$OUT/fixed_baselines/seed$SEED
  H=$OUT/heldout/seed$SEED
  RUN scripts/primary_run.py --base-seed "$SEED" --output-dir "$P"
  RUN scripts/fixed_baselines.py --base-seed "$SEED" --primary-dir "$P" --output-dir "$B"
  RUN scripts/heldout_trials.py --base-seed "$SEED" --primary-dir "$P" \
    --baselines-dir "$B" --output-dir "$H"
  RUN scripts/heldout_tables.py --base-seed "$SEED" --trials-dir "$H"
  RUN scripts/sensitivity.py --base-seed "$SEED" --output-dir "$OUT/sensitivity/seed$SEED"
  mark "seed$SEED"
done

RUN scripts/figures.py --heldout-dir "$OUT/heldout/seed$PRIMARY" \
  --sensitivity-dir "$OUT/sensitivity/seed$PRIMARY" --output-dir "$OUT/figures"
RUN scripts/exact_check.py > "$OUT/exact_check.txt"
RUN scripts/independent_checks.py --results "$OUT" > "$OUT/independent_checks.txt"
RUN scripts/compare_seeds.py --primary-dir "$OUT/primary/seed$PRIMARY" \
  --second-dir "$OUT/primary/seed$SECOND" --output-dir "$OUT/seed_comparison"
RUN scripts/make_tables.py --results-dir "$OUT"
printf '{"run_date": "%s", "mode": "%s"}\n' "$(date -u +%Y-%m-%d)" "$MODE" > "$OUT/run_info.json"
mark figures-and-tables

# Supplementary analyses (no new data): docs/preregistered_expectations.md.
RUN scripts/operating_characteristics.py --results-dir "$OUT" \
  --output-dir "$OUT/operating_characteristics"
RUN scripts/context_free_baseline.py --results-dir "$OUT" --output-dir "$OUT/context_free"
mark supplementary

RUN scripts/verify_outputs.py --results-dir "$OUT" \
  --receipt "$CHK/verification_receipt.json" > "$CHK/verify.txt" \
  || { cat "$CHK/verify.txt"; exit 1; }
if RUN scripts/compare_outputs.py results "$OUT" --summary "$CHK/comparison.json" \
  > "$CHK/compare.txt"; then
  STATUS=0
else
  STATUS=1
fi
mark verify-and-compare
echo "total $(($(date +%s) - T0)) s" >> "$CHK/timings.txt"
cat "$CHK/compare.txt"
exit $STATUS
