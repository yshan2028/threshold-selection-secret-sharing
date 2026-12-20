#!/bin/sh
# Optional: rerun the twelve further seeds of Section 7.1 and compare them with
# results_seeds/. Takes about 10-20 minutes.
#
#   sh reproduce_seeds.sh            run in the pinned Docker image
#   sh reproduce_seeds.sh --native   run with the local python3
#
# Writes rerun_seeds/. Prints PASS and exits 0 only if every retained
# context_cells.csv, decisions.csv and the summary match byte for byte.
set -eu
cd "$(dirname "$0")"
IMG=threshold-selection
OUT=rerun_seeds
REF=results_seeds

if [ ! -f data/amazon-purchases.csv ]; then
  echo "FAIL: data/amazon-purchases.csv is missing; run sh data/get_data.sh" >&2
  exit 1
fi
rm -rf "$OUT"
mkdir -p "$OUT"

if [ "${1:-}" = "--native" ]; then
  export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg OPENBLAS_NUM_THREADS=1
  RUN() { "${PYTHON:-python3}" "$@"; }
else
  docker build -q -t "$IMG" ${DOCKER_BUILD_ARGS:-} . > /dev/null
  RUN() { docker run --rm --network none -v "$PWD:/repo" -w /repo "$IMG" python "$@"; }
fi

for SEED in $(cat "$REF/seeds.txt"); do
  T=$OUT/tmp/seed$SEED
  RUN scripts/primary_run.py --base-seed "$SEED" --output-dir "$T/primary" > /dev/null
  RUN scripts/fixed_baselines.py --base-seed "$SEED" --primary-dir "$T/primary" \
    --output-dir "$T/fixed_baselines" > /dev/null
  RUN scripts/heldout_trials.py --base-seed "$SEED" --primary-dir "$T/primary" \
    --baselines-dir "$T/fixed_baselines" --output-dir "$OUT/seed$SEED" > /dev/null
  RUN scripts/heldout_tables.py --base-seed "$SEED" --trials-dir "$OUT/seed$SEED" > /dev/null
  echo "seed $SEED done"
done
RUN scripts/summarize_seeds.py --primary results/heldout/seed20260928 \
  --seeds-dir "$OUT" --seeds "$REF/seeds.txt" --output "$OUT/summary.csv"

STATUS=0
for SEED in $(cat "$REF/seeds.txt"); do
  for FILE in context_cells.csv decisions.csv; do
    cmp -s "$REF/seed$SEED/$FILE" "$OUT/seed$SEED/$FILE" \
      || { echo "DIFF seed$SEED/$FILE"; STATUS=1; }
  done
done
cmp -s "$REF/summary.csv" "$OUT/summary.csv" || { echo "DIFF summary.csv"; STATUS=1; }
if [ $STATUS -eq 0 ]; then echo PASS; else echo FAIL; fi
exit $STATUS
