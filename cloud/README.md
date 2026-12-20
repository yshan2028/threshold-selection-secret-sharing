# Cloud pilot (Table 8)

Five custodian VMs and one coordinator VM in one AWS Lightsail availability
zone in Sydney (Ubuntu 24.04 LTS, 2 vCPUs, 2 GB RAM each), three sequential
runs on 18 November 2026. The run settings are in `pilot.json` (seed 20261117,
two cycles of 128 calibration and 24 held-out requests per scenario, 200 ms
deadline, seven fault scenarios). The run protocol is in
[protocol.md](protocol.md). The records are in `runs/cloud-aws-sydney-20261118-{a,b,c}`.

## Check the records (no network)

```sh
python3 scripts/check_cloud_pilot.py runs/cloud-aws-sydney-20261118-a
```

## Rerun on your own hosts

Python 3.12+ and OpenSSH on the coordinator; Python 3.12+ on each custodian.

1. Build the code bundle:
   `python3 scripts/build_cloud_bundle.py --output-dir cloud-build/<name>`.
2. On each custodian, create a non-root user `paper2` with key-only SSH.
   Allow SSH from the coordinator only; the application port stays on
   loopback.
3. Check each host key through a trusted channel and write a private
   inventory based on `inventory.example.json`.
4. Deploy and run:

```sh
python3 scripts/deploy_cloud_bundle.py --archive <bundle.zip> --inventory <inventory.json> --execute
python3 scripts/run_cloud_pilot.py --config cloud/pilot.json --inventory <inventory.json> \
  --output-dir runs/<new-run> --run-id <new-run> --execute
python3 scripts/check_cloud_pilot.py runs/<new-run>
```

Network timing differs between hosts, so latencies are not expected to match
the stored runs. The scripts start and stop only their own custodian
processes; they do not create or delete cloud resources.

`Dockerfile.rehearsal`, `rehearsal-entrypoint.sh`, `budget.template.json`,
`scripts/cloud_local_rehearsal.py` and `scripts/cloud_budget.py` were used only
to test deployment before the pilot. They stay because the stored runs record
their hashes.
