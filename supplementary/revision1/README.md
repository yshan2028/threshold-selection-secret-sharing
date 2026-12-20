# Exact tests, correlated logs, and schedule replay

The settings of `exact_analyses.py`, `blocks.py`, `replay.py`, and the TCP runs were
fixed in [PLAN.md](PLAN.md) before they ran. `recommended.py`, `robustness.py`,
`replay_recommended.py`, and `structural.py` were added afterwards; they evaluate the recommended setting and
TrustTrade's lower limit on the same logs, trials, and models. The only new
random draws are the bootstrap resamples behind the intervals in Table 6 and those
of the recommended setting in Section 6.2.
No dataset download is needed.

| Paper item | Script | Output |
|---|---|---|
| Proposition 1 check over 600 settings; pilot cut-offs (Sections 3.5, 4.5) | `extra.py`, `cutoffs.py` | printed |
| Table 4; 14-seed decisions; policy floors (7.2); beta parameters (7.3); group-dependent responses (7.4); optimizer on the 45-cell grid (6.2); cut-off and lookup costs (8.2) | `exact_analyses.py` | `exact_results.json` |
| Lower limit of TrustTrade's Eq. (10) on the 45-cell grid (6.2) | `structural.py` | printed |
| Recommended setting (unsplit exact test, t <= n - 1) in Tables 2, 3, 5 and 6 and in Sections 5.1, 5.3, 5.4, 5.5 and 6.1 | `recommended.py` | `recommended_results.json` |
| Recommended setting under within-request correlation and drift (7.3) | `robustness.py` | `robustness_results.json` |
| Table 11 | `blocks.py` | `blocks_results.json`, `blocks.log` |
| Table 9 and its text; replay check against recorded runs | `replay.py` | `replay_results.json`, `replay.log` |
| Recommended setting against fixed thresholds in the middle group (6.2); exact-test curve of Fig. 4 | `replay_recommended.py` | `replay_recommended_results.json` |
| Ten end-to-end runs over local TCP | `run_tcp_seeds.sh` | `tcp_runs.tar.xz` |

```sh
cd supplementary/revision1
mkdir -p tcp_runs && tar xJf tcp_runs.tar.xz -C tcp_runs   # used by the replay check
P=python3   # Python 3.12 with the packages in ../../requirements-lock.txt, as in the Docker image
$P exact_analyses.py
$P recommended.py     # also reproduces the base setting's entries of Table 8
$P robustness.py
$P blocks.py
$P replay.py          # about 5 minutes
$P replay_recommended.py
python3 ../../scripts/check_local_nodes.py tcp_runs/seed-202612151
```

The same environment as the main study is enough. With the packages in
`requirements-lock.txt` (NumPy 2.3.4, SciPy 1.18.1) every printed result and
every integer matches the stored files; stored decimals can differ in the last
digits (at most 5e-14 relative), and run times differ.

## Random streams

| Draws | Generator and seed |
|---|---|
| Block logs (Table 11) | NumPy `default_rng(SeedSequence([20261215, 1, n, q, B, c]))`, `c` = chunk index |
| Fault schedules (Table 9) | NumPy `default_rng(SeedSequence([20261215, 2, c]))`, `c` = chunk index |
| Bootstrap intervals of the recommended setting where its thresholds differ from the base setting (Table 6) | NumPy `default_rng(SeedSequence([20261215, 3]))` |
| Bootstrap intervals of the recommended setting (Section 6.2) | NumPy `default_rng(SeedSequence([20261215, 4]))` |
| TCP runs | base seeds 202612151 to 202612160; each custodian fault is seeded by a hash of (base seed, request, custodian) |

Runtimes in `exact_results.json` depend on the machine.

The `git_head` value `5ab6539` in the `provenance.json` of each TCP run names
the code version used for these runs. The repository history was later
re-authored, so the same code is now commit `0bcbd0f`. The checker compares
the SHA-256 of each file, not the commit name, so the check is unaffected.
