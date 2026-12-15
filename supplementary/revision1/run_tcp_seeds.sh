#!/bin/sh
# Ten fresh fault realisations through the multi-process TCP harness (PLAN.md, F).
set -eu
cd "$(dirname "$0")"
for i in 1 2 3 4 5 6 7 8 9 10; do
  seed=$((20261215 * 10 + i))
  cfg="tcp_runs/config-$seed.json"
  sed -e "s/\"seed\": [0-9]*/\"seed\": $seed/" -e 's/"committees": \[5, 9\]/"committees": [5]/' \
      -e 's/"deadline_ms": 80/"deadline_ms": 200/' ../../config/local_nodes_preflight.json > "$cfg"
  python3 ../../scripts/run_local_nodes.py --config "$cfg" --output-dir "tcp_runs/seed-$seed" > "tcp_runs/$seed.log" 2>&1
  echo "$seed done"
done
