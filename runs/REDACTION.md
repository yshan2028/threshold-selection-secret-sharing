# Redaction of run records

Before publication, two kinds of value were replaced in the run records below.
All other content is unchanged, and the checkers still pass
(`scripts/check_cloud_pilot.py` on the three AWS runs,
`scripts/check_local_nodes.py` on the local run).

| Files | Replaced value | Replacement |
|---|---|---|
| `cloud-aws-sydney-20261118-{a,b,c}/inventory.json` | public IPv4 addresses of the five cloud hosts | `203.0.113.1`–`203.0.113.5` (RFC 5737 documentation range), one fixed address per host |
| `cloud-ssh-rehearsal-20261116-a/pilot/failure.json`, `cloud-ssh-rehearsal-20261116-a/rehearsal-report.json`, `local-nodes-20261116-a/provenance.json` | absolute paths on the operator's workstation | `<python>`, `<repo>`, `<home>` |

The affected `manifest.json` files were updated with the new SHA-256 values of
the edited files. Docker-internal addresses (`172.17.0.x`) and the generic
remote path `/home/paper2` were left as recorded. The unredacted records are
kept privately by the authors.
