# Cloud Pilot Protocol And Preparation Contract

Date: 2026-11-16. Status: engineering preparation authorized; remote execution,
resource rental, prices and formal scientific design NOT approved.
No manuscript or primary result change is authorized by this document.

## Specify And Plan

Goal: port the verified threshold-component experiment to separately addressed
Linux hosts, retaining matched responses, decisions fixed before held-out
requests, actual Shamir reconstruction and visible errors. Reuse the local
material/decision/collection functions without editing the frozen local files.

Transport is OpenSSH local forwarding. One persistent authenticated tunnel per
custodian connects a coordinator loopback port to the remote loopback service.
The share protocol is not publicly exposed. SSH transport, encryption and tunnel
scheduling are part of this measured system; it is not raw TCP cloud latency.
Share preparation and tunnel setup remain outside the collection deadline.

The runtime inventory has explicit local-rehearsal and remote-pilot modes.
A localhost Docker rehearsal must remain labeled `local-ssh-rehearsal-only`,
even if containers have distinct hostnames. A remote pilot requires distinct
SSH addresses and observed Linux machine/boot identities. Distinct VMs do not
prove independent physical servers, racks, regions, failures or production use.
The minimal rehearsal image supplies the same all-zero machine-ID fixture to
every container; only local mode accepts their shared machine/boot identity.

## Contracts

- Python 3.12+ standard library; OpenSSH client on coordinator and server on nodes.
- Non-root dedicated account, public-key login, pinned known-host keys obtained
  through a trusted channel; `BatchMode=yes`, `StrictHostKeyChecking=yes`,
  `IdentitiesOnly=yes`, loopback-only local forwards, forwarding failure fatal.
  Do not use `accept-new`, `ssh-keyscan` as a trust decision, or password fallbacks.
- Node operations are `start`, `status`, `stop` for one validated run ID.
  Stop verifies Linux PID start ticks and command-line run identity before
  signaling; it does not kill arbitrary Python processes or other runs.
- Node lifetime is bounded even if the coordinator dies. Remote VM/disk/network
  teardown is still a separate operator responsibility; stopping a process is
  not resource deletion or proof of no further cloud charges.
- Node source hashes must match the bundle before collection. Retain environment,
  PID, process start ticks, host identity, source hashes and SSH logs.
- Default runner is a nonconnecting preparation check. Actual connections require
  `--execute`; remote mode additionally requires explicit target authorization,
  provider, region, budget cap and existing protected key/known-host files.
- Preparation, start, tunnel, collection and cleanup failures are retained.
  A cleanup failure makes the run fail. No silent restart after a crashed run.
- No cloud-provider API, resource provisioning, billing credential discovery,
  SSH-key upload, private manuscript transfer, Git commit or submission.

## Pilot Parameters (Not Confirmatory)

`pilot.json` is a proposed engineering pilot: five custodians plus a coordinator,
two process cycles, seven fixed scenarios, 128 calibration and 24 held-out
requests per condition, 200 ms deadline and at least 100 ms between request
starts (slow requests can make the effective interval longer).
The deadline is deliberately distinct from the 80 ms loopback pilot and is not
selected after seeing cloud outcomes. Sample counts exercise paths, not power.
Actual cloud RTT, throughput, time dependence and precision remain unmeasured.

The original three threshold arms and their synthetic risk inputs are unchanged:
calibrated, Fixed-5 component and Eq. (12) with matched policy minima. The full
TrustTrade optimizer is not run. Published weights exist; defensible deployment
cost/risk mappings still need a separate decision before full APCS claims.
The largest-feasible rule is not changed to avoid n-of-n selections after seeing
their outage cost. Reject decisions are retained separately from completion.

Faults are the same declared application-level schedules as the local protocol.
In the restart scenario the coordinator actually stops custodian 1 through SSH,
leaves it stopped for four held-out requests, then starts a verified new process.
This is a process outage, not a VM reboot or natural cloud failure.
The collector never uses a remote wall clock to judge the common deadline.

## Trace And Tasks

| Requirement | Implementation | Verification |
|---|---|---|
| Preserve algorithm and frozen outputs | import existing pure/collection functions | original artifact checker |
| Authenticated multi-address connection | cloud transport and pinned SSH | positive and wrong-host-key rehearsal |
| Real process outage/recovery | custodian supervisor, run-scoped PID identity | lifecycle plus four-request dead interval |
| Source and response provenance | remote status, per-node events, commitments | independent cloud artifact checker |
| Fail closed before remote authorization | inventory/config validation, default dry run | unit tests and example inventory check |
| Bounded cleanup | stop verified process, close owned tunnel, node lifetime | process/tunnel/container inspection |
| Secret-free deliverable | explicit bundle file allowlist and hashes | ZIP path/content/hash comparison |

## Formal Study Decisions Still To Freeze

Do not promote this pilot to confirmatory Results. Before rental for a formal
study, the author must resolve and approve:

1. Primary endpoint and comparison scope: threshold components or complete APCS.
2. Primary committee size, topology, regions/zones, payload, concurrency, deadline,
   calibration window, test windows and independent run-cycle units.
3. Target precision or effect size and the number of independent units.
   Paired completion differences are in {-1, 0, 1}; a conservative variance
   bound is 1, not .25. Request count alone does not supply independent units
   under temporal dependence; do not extrapolate 24 pilot requests into power.
4. Conditional/common-applicability analysis, rejection coverage and policy
   violations, correlation-aware intervals and multiple-comparison handling.
5. Natural baseline versus injected outages, all exclusion rules and how failed
   runs are retained; no choosing only favorable periods.
6. Exact provider quotation, spend cap, duration and teardown ownership.

24-48 hours is a candidate rental window, not an established sufficient duration.
No numerical formal sample size or cloud price is fabricated in this package.

## Technical Sources

Official OpenSSH `ssh(1)`, `ssh_config(5)`, `sshd_config(5)` and `sshd(8)`,
queried through Context7 on 2026-11-16:
`https://github.com/openssh/openssh-portable`.
Official Docker documentation for localhost ephemeral port publishing and port
inspection, queried the same date: `https://github.com/docker/docs`.
Cloud pricing, region selection and provider firewall rules are not yet verified.
