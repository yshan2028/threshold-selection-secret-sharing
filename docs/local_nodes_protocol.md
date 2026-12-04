# Local Multi-Process Preflight

Date: 2026-11-16. Author authorization: the conversation instruction to implement
the local-first plan, before any cloud rental. This is a new supplementary
engineering preflight, not a replacement for the frozen simulation results or
a registered confirmatory study. No new research question is introduced.

## Scope

Run separate custodian processes on loopback TCP. Store actual Shamir shares,
collect and check them, and reconstruct a synthetic test secret. Reuse
`scripts/threshold_rule.py`; leave its established outputs unchanged.
No purchase data, personal records or production credentials are needed.

The first configuration is fixed in `config/local_nodes_preflight.json` before
running: 5/9 custodians, two process cycles, 128 calibration requests and 24
held-out requests per condition, 80 ms common collection deadline. The sample
sizes exercise code paths; they do not establish precision or power for a
formal scientific comparison. No cloud deployment, purchase or public listener
is authorized by this configuration.

## Comparators And Source

Source: Chen, Li and Gong, TrustTrade, *Electronics* 15(12), 2646 (2026),
DOI `10.3390/electronics15122646`, Sections 4.2 and 5.1, Equations (8)-(12),
Table 5. Local publisher PDF reread 2026-11-16 (publisher HTTP access returned
403; no current correction/retraction-status claim):
`https://www.mdpi.com/2079-9292/15/12/2646`.

- `calibrated`: the paper's largest feasible threshold, using the same policy
  minima, availability requirements and Bonferroni-adjusted Wilson bound.
- `fixed5_component`: Shamir threshold 5, the threshold component of the
  published Fixed-Escrow baseline. No settlement, ledger, AEAD or shard-layout
  performance is reproduced here.
- `tt_eq12_matched_policy`: Equation (12)'s initializer/fallback, with the same
  policy minimum used by our method. It is a named adaptation, not complete
  APCS or TrustTrade.

For the last comparator, synthetic five-dimensional risk vectors are all-zero,
all-0.5, and all-one for low/middle/high. The reference history equals the
current vector; redistribution and long-duration flags are false. Use the
published lambda and beta defaults. These are declared diagnostic inputs,
not risk labels inferred from purchases. The shared policy minimum comes from
Paper 2, not TrustTrade's original normal/high defaults of 3/5.

The published objective weights are available: (0.45, 0.20, 0.20, 0.15).
The full objective is not run: deployment-specific latency and policy-penalty
functions, and a justified real-data risk mapping, remain unresolved.
The objective adapter must reject absent costs, not silently substitute them.
Equation (12) results cannot close the complete-APCS comparison gap.

## Matching And Timing

Each request gives every node one bundle containing separate shares for every
selected method/context. The node returns that bundle once, so all arms see
the same physical response and injected fault schedule. Preparation is outside
the release timer. This is a matched threshold-component test, not a comparison
of separately deployed end-to-end services.

The coordinator uses a single monotonic clock. Validity checks and actual
reconstruction must finish before the common deadline. Node timestamps are
not compared across clocks. The collector does not count duplicate node
identities, out-of-field values, wrong request/nonces, or a share that does not
match its pre-stored SHA-256 commitment. This is a trusted-dealer integrity
check, not Pedersen VSS or an authenticated production protocol.

Calibration uses real TCP responses containing a test token. Held-out requests
use fresh sharing material. Calibration ends before threshold decisions are
written, and held-out execution starts afterward. No held-out result changes
the decisions. Synthetic random streams use SHA-256 identities including
phase, cycle, committee and scenario, not overlapping arithmetic seed offsets.

Fault schedules are generated before calibration. Each scenario is run without
selecting outcomes:

- Healthy: small server-side delays, no intended failure.
- Omission: 20% independent application-response omissions.
- Slow: 30% responses delayed beyond the deadline.
- Burst: the first half of nodes omit responses for two of every eight requests.
- Invalid share: node 1 corrupts the value on every fourth request.
- Duplicate identity: node 1 falsely claims node 2's identity on every fourth
  request; neither arm may count it twice.
- Process restart: healthy calibration; in the middle of held-out execution
  terminate node 1, leave it down for four requests, and start a fresh process.
  This intentionally changes the process after calibration. Log exit and
  recovery PIDs; do not claim same-distribution calibration.

Omissions and delays are injected by application code. They are not observed
cloud outages or operating-system packet loss. Same-host resource contention
and scheduler noise are retained in the logs.

## Outputs And Acceptance

Every run uses a new output directory and refuses overwrite. Preserve the
configuration, code hashes, runtime/host information, plan, decisions,
per-node response events, per-arm outcomes, process lifecycle events, summary
and failures. A failed run remains failed; corrections require another run ID.

Engineering acceptance:

1. All nodes are distinct processes and close after the run.
2. Share collection and reconstruction agree with independently checked
   distinct valid-share counts; corrupt/duplicate shares are excluded.
3. A rejected decision has no completion outcome, not a false failure.
4. Timing, timeout and transport errors are visible, not removed.
5. Restart produces an observed dead interval and a different recovery PID.
6. The independent output checker recomputes counts, commitments, decisions
   and summaries from retained files.

Do not publish confidence intervals treating these deliberately patterned
requests as independent samples. Completion is a descriptive pilot measurement,
not an exact probability or production risk bound. Repeated local cycles do
not establish independent machine failures.

## After Local Verification

Freeze a formal cloud protocol, precision/sample-size target, durations,
payloads, fault rates and decision rules before rental. Start with five
custodians plus a coordinator; nine plus a coordinator is a candidate for
the actual comparison. A 24-48 hour rental is only a proposed execution window,
not an already validated duration. Region/topology, access control, cost cap,
resource teardown and authorization remain separate cloud gates.
