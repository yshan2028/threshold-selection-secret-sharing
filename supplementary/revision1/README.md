# Exact tests, correlated logs, and schedule replay

Settings were fixed in [PLAN.md](PLAN.md) before the analyses ran. No dataset
download is needed.

| Paper item | Script | Output |
|---|---|---|
| Proposition 1 check over 600 settings; pilot cut-offs (Sections 3.5, 4.5) | `extra.py`, `cutoffs.py` | printed |
| Table 7; 14-seed decisions; policy floors (6.3); beta parameters (6.4); group-dependent responses (6.5); optimizer on the 45-cell grid (6.8); cut-off and lookup costs (7.2) | `exact_analyses.py` | `exact_results.json` |
| Lower limit of TrustTrade's Eq. (10) on the 45-cell grid (6.8) | `structural.py` | printed |
| Table 9 | `blocks.py` | `blocks_results.json`, `blocks.log` |
| Table 11 and its text; replay check against recorded runs | `replay.py` | `replay_results.json`, `replay.log` |
| Ten end-to-end runs over local TCP | `run_tcp_seeds.sh` | `tcp_runs.tar.xz` |

```sh
cd supplementary/revision1
mkdir -p tcp_runs && tar xJf tcp_runs.tar.xz -C tcp_runs   # used by the replay check
P="uv run --no-project --python 3.12 --with numpy==1.26.4 --with scipy==1.14.1 python"
$P exact_analyses.py
$P blocks.py
$P replay.py          # about 5 minutes
python3 ../../scripts/check_local_nodes.py tcp_runs/seed-202612151
```

## Random streams

| Draws | Generator and seed |
|---|---|
| Block logs (Table 9) | NumPy `default_rng(SeedSequence([20261215, 1, n, q, B, c]))`, `c` = chunk index |
| Fault schedules (Table 11) | NumPy `default_rng(SeedSequence([20261215, 2, c]))`, `c` = chunk index |
| TCP runs | base seeds 202612151 to 202612160; each custodian fault is seeded by a hash of (base seed, request, custodian) |

Runtimes in `exact_results.json` depend on the machine.
