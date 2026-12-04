# Cloud Pilot Preparation

Status: source package and local SSH rehearsal only. No rented hosts, verified
provider quote or remote execution is implied. See [protocol.md](protocol.md).
This is the threshold-component pilot, not complete TrustTrade/APCS.

## Prepare Without Connecting

Python 3.12+, standard library. The coordinator also needs OpenSSH client tools.

```sh
python3 scripts/run_cloud_pilot.py
python3 scripts/build_cloud_bundle.py --output-dir cloud-build/prep-20261116-a
```

The first command makes zero network connections and should report authorization
blocked with the example inventory. The second creates an allowlisted ZIP,
expanded bundle, SHA-256 manifest and byte-equality verification report.
Only source, proposed pilot config and documentation are packaged. No credentials,
manuscript, purchase dataset, primary results or existing run records are included.
Use a new output directory on every build/run.

## Local SSH Rehearsal

Requires a running local Docker engine and downloads a Python/OpenSSH image.
No cloud account is needed; only 127.0.0.1 SSH ports are published.

```sh
python3 scripts/cloud_local_rehearsal.py \
  --bundle cloud-build/prep-20261116-a/bundle \
  --output-dir runs/cloud-ssh-rehearsal-20261116-a
python3 scripts/check_cloud_pilot.py runs/cloud-ssh-rehearsal-20261116-a/pilot
```

The rehearsal creates five disposable SSH containers, generates temporary keys,
pins their locally generated host keys, verifies wrong-key rejection, installs
the actual ZIP through SSH and checks overwrite refusal. It then runs all seven
scenarios, including a real custodian stop/restart, independently replays the
artifacts, and removes its containers and temporary private keys. Its pilot is
one cycle, 128 calibration/16 held-out requests, 100 ms deadline and 5 ms minimum
request-start interval. The cloud draft is deliberately different and remains
unrun. Docker/network scheduling can change timing; do not demand exact timing
equality or treat the containers as independent physical machines.
The minimal image uses a shared, explicitly synthetic all-zero machine-ID
fixture; it does not manufacture distinct host identities.

## After Rental Is Separately Authorized

Proposed pilot topology: five custodian VMs and one coordinator, one provider
and one documented region initially. An indicative resource request, not a
verified purchasable SKU: Linux/Python 3.12, 1-2 vCPU, 1-2 GB RAM, 10-20 GB disk
per VM, no GPU. Record actual instance class, CPU credit/burst policy and software.
No final instance type, zone placement or performance suitability is asserted.

1. Select provider/region and obtain an official dated quote. Complete
   `budget.template.json`, including compute, disks, addresses, traffic and
   taxes/other charges as applicable; a zero charge must be explicit, not missing.
   `python3 scripts/cloud_budget.py <quotation.json>` computes only the supplied
   rates. It does not enforce provider billing or infer authorization.
2. Approve exact targets, spend cap, runtime, operator and teardown. Confirm the
   formal-study decisions in the protocol separately; this runner refuses to
   relabel a pilot as confirmatory.
3. On each fresh custodian, create non-root `paper2` with key-only SSH and Python
   3.12+. Permit coordinator-to-custodian SSH only. The application port is
   loopback-only; do not open it in cloud ingress rules.
4. Obtain each SSH host-key fingerprint through the provider console or another
   trusted channel, compare it and build the coordinator's `known_hosts`.
   Network key scanning by itself is not identity verification.
5. Prepare a private inventory outside the bundle: real endpoints, absolute key
   and known-host paths, deployment root under `/home/paper2/`, provider, region,
   approved cap and explicit `authorised_for_remote: true`. Key mode must be 600.
6. Review offline checks before executing these commands on the coordinator:

```sh
python3 scripts/deploy_cloud_bundle.py --archive paper2-cloud-bundle.zip \
  --inventory /private/approved-inventory.json
python3 scripts/run_cloud_pilot.py --config cloud/pilot.json \
  --inventory /private/approved-inventory.json
```

Only after explicit execution authorization add `--execute`. Pilot execution also
requires a new `--output-dir` and unique `--run-id`. Deployment refuses nonempty
roots rather than overwriting another code revision. It does not create VMs,
users, firewall rules, billing resources or SSH credentials.

## Retained Outputs And Cleanup

The runner retains config, sanitized inventory, plan, source hashes, remote Linux
identities/PIDs/start ticks, tunnel logs, server-log tails, calibrated decisions,
raw responses/commitments, reconstruction outcomes, summary and failures.
No private keys are copied to the result directory.

Each custodian lifetime is bounded by the configured pilot timeout. The
coordinator stops only its verified run-scoped custodian processes and waits for
its SSH tunnels to close. Failure to clean up is a failed run, not success.
VMs, disks, snapshots, addresses, gateways and provider charges are NOT deleted
or controlled by this runner. After fetching/validating records, the authorized
operator must explicitly tear down the rented resources and inspect billing.

For a lost coordinator, use `cloud_custodian.py status` / `stop` on the affected
host with the exact run ID and state directory; never run `pkill python`.
Retain failures and use a new run ID after a reviewed correction.
