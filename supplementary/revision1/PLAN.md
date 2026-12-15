# Revision analyses: settings fixed before running (2026-12-15)

This is a dated plan, not a time-stamped preregistration. All results are reported.

Common: policy floors, p_min, committee sizes, q levels and m = 1,000 as in
`scripts/threshold_rule.py`; alpha = 0.05.

A. Calibration rules on the same counts (closed form): split Wilson (paper),
   split exact, unsplit Wilson, unsplit exact, and an e-value test with a
   uniform mixture over (p_min, 1], split and unsplit. Report expected unsafe
   cells, largest cell, refusals, choices below the oracle; decisions on the
   primary log; critical counts at m = 128 and the pilot decisions.
B. Within-request correlation: list q', the beta parameters, r and the induced
   custodian-level correlation for every q and rho.
C. Serial blocks at rho = 0.10: 20,000 independent logs of 1,000 requests,
   B in {1, 10, 50, 200}. Simultaneous 95% Clopper-Pearson upper limits over the
   45 cells. Added comparator: unsplit exact test on one request per block.
D. Group-dependent responses inside one stratum: q_low = q + d, q_middle = q,
   q_high = q - d (capped at 0.99), d in {0.02, 0.05}. Pooled log of 1,000
   requests drawn with the held-out group weights versus separate group logs of
   1,000 requests. Closed form, unsplit exact and split Wilson.
E. Policy floors: t_min ratios (0.5,0.7), (0.6,0.8), (0.7,0.9) for the middle and
   high groups, and one common floor ceil(0.6n) for all groups; expected
   refusals, unsafe cells, t = n share, coverage gain over CF-high.
F. Pilot schedules, n = 5. A schedule-level replay (a share is valid iff the
   injected fault leaves it valid before the 200 ms deadline) must reproduce every
   custodian status and outcome of the three AWS runs; then 2,000 new schedule
   seeds, each with 128 calibration and 24 held-out requests per scenario.
   Scenarios: the seven of the pilot, plus shifts: calibration omission rate 0.02,
   held-out rate in {0.02, 0.05, 0.10, 0.20}; and a restart whose start is uniform
   over the held-out window, four requests long.
   Rules: max F (split Wilson), max F (unsplit exact), capped at n-1 (both
   bounds), fixed 4, fixed 5, Eq. (12), Eq. (12) at the adjacent threshold,
   TrustTrade optimizer. Report acceptance, completion over offered requests,
   completion over accepted requests, paired differences over jointly accepted
   requests; 95% percentile bootstrap over schedules (2,000 resamples).
   Ten further seeds are run through the multi-process TCP harness.
G. TrustTrade optimizer, Eqs. (9)-(11): published weights (0.45,0.20,0.20,0.15),
   p = 0.20. alpha_resp: published 0.92, or the mean custodian delivery rate in
   the same calibration log. Latency cost t^a, a in {0.5,1,2}. Policy penalty
   max(0, t_pref - t), t_pref in {t_min, ceil(0.8n), n}. Weights: published, and
   the availability weight raised to 0.45 and 0.70 with the others scaled.
   Risk mapping (low, middle, high): (0,0.5,1), (0,0.25,0.5), (0,0,0).
   Reference setting: published weights, log-based alpha_resp, a = 1,
   t_pref = t_min, mapping (0,0.5,1).
H. Costs: time to compute the cut-offs once, and to look up one decision.
