# Redaction of run records

Before publication, the public IP addresses in the run records below were replaced.
All other content is unchanged, and the checkers still pass
(`scripts/check_cloud_pilot.py` on the three AWS runs).

| Files | Replaced value | Replacement |
|---|---|---|
| `cloud-aws-sydney-20261118-{a,b,c}/inventory.json` | public IPv4 addresses of the five cloud hosts | `203.0.113.1`–`203.0.113.5` (RFC 5737 documentation range), one fixed address per host |

The affected `manifest.json` files were updated with the new SHA-256 values of
the edited files. The generic remote path
`/home/paper2` was left as recorded. The unredacted records are
kept privately by the authors.
