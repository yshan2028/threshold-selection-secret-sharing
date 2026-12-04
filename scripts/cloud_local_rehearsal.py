"""Exercise deployment and SSH pilot using ONLY disposable localhost containers."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
import traceback
import uuid

from check_cloud_pilot import inspect
from cloud_transport import load_inventory, supervisor
from deploy_cloud_bundle import deploy
from run_cloud_pilot import run
from run_local_nodes import write_json


def command(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, timeout=60, **kwargs).stdout.strip()


def keygen(path):
    command(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(path)])
    path.chmod(0o600)


def rehearse(bundle, output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    bundle = Path(bundle).resolve()
    archive = bundle.parent / "paper2-cloud-bundle.zip"
    if not archive.is_file():
        raise ValueError("Use the bundle directory produced by build_cloud_bundle.py.")
    token = uuid.uuid4().hex[:10]
    image = f"paper2-ssh-rehearsal:{token}"
    containers = []
    result = {"status": "FAIL", "evidence_level": "local-ssh-rehearsal-only",
              "cloud_connections": 0, "cloud_resources_created": 0}
    try:
        with (output / "docker-build.log").open("w") as log:
            subprocess.run(["docker", "build", "-f", str(bundle / "cloud/Dockerfile.rehearsal"),
                            "-t", image, str(bundle)], stdout=log, stderr=subprocess.STDOUT,
                           check=True, timeout=600)
        result["image"] = json.loads(command(["docker", "image", "inspect", image]))[0]["Id"]
        with tempfile.TemporaryDirectory(prefix="paper2-ssh-keys-") as directory:
            keys = Path(directory)
            keys.chmod(0o700)
            client = keys / "client"
            client.mkdir()
            keygen(client / "identity")
            known = keys / "known_hosts"
            known_lines, nodes = [], []
            for node_id in range(1, 6):
                private = keys / f"node{node_id}"
                private.mkdir()
                keygen(private / "host_ed25519")
                shutil.copy2(client / "identity.pub", private / "authorized_keys")
                name = f"paper2-reh-{token}-node{node_id}"
                container = command(["docker", "run", "-d", "--name", name,
                                     "--label", f"paper2.rehearsal={token}",
                                     "--memory", "256m", "--cpus", "0.5", "--pids-limit", "64",
                                     "-p", "127.0.0.1::22",
                                     "-v", f"{private}:/run/experiment:ro", image])
                containers.append(container)
                state = json.loads(command(["docker", "inspect", container]))[0]
                port = int(state["NetworkSettings"]["Ports"]["22/tcp"][0]["HostPort"])
                for _ in range(100):
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=.1):
                            break
                    except OSError:
                        time.sleep(.05)
                else:
                    raise TimeoutError("Local SSH container did not listen.")
                public = (private / "host_ed25519.pub").read_text().split()
                known_lines.append(f"[127.0.0.1]:{port} {public[0]} {public[1]}\n")
                nodes.append({"id": node_id, "host": "127.0.0.1", "ssh_port": port,
                              "user": "paper2", "root": "/home/paper2/paper2-cloud",
                              "service_port": 24100 + node_id})
            known.write_text("".join(known_lines))
            inventory = {"schema": "paper2-ssh-inventory/1", "mode": "local-ssh-rehearsal",
                         "authorised_for_remote": False, "provider": "local-docker",
                         "region": "same-host", "cost_cap_usd": None,
                         "key_file": str(client / "identity"), "known_hosts": str(known), "nodes": nodes}
            inventory_path = keys / "inventory.json"
            write_json(inventory_path, inventory)
            load_inventory(inventory_path, execute=True)
            wrong = keys / "wrong_known_hosts"
            wrong_public = (keys / "node2/host_ed25519.pub").read_text().split()
            wrong.write_text(f"[127.0.0.1]:{nodes[0]['ssh_port']} {wrong_public[0]} {wrong_public[1]}\n")
            bad = {**inventory, "known_hosts": str(wrong)}
            try:
                supervisor(bad, nodes[0], "hostkey-negative", "status", 600)
            except RuntimeError as exc:
                if "Host key verification failed" not in str(exc):
                    raise
                result["wrong_host_key_rejected"] = True
            else:
                raise AssertionError("Wrong host key was accepted.")
            result["deployment"] = deploy(archive, inventory)
            subset = copy.deepcopy(inventory)
            subset["nodes"] = subset["nodes"][:1]
            try:
                deploy(archive, subset)
            except RuntimeError as exc:
                if "Refusing to overwrite" not in str(exc):
                    raise
                result["existing_deployment_preserved"] = True
            else:
                raise AssertionError("Nonempty deployment was overwritten.")
            config = json.loads((bundle / "cloud/pilot.json").read_text())
            config.update({"cycles": 1, "heldout_requests": 16, "deadline_ms": 100,
                           "request_interval_ms": 5, "hard_timeout_seconds": 600})
            config_path = output / "rehearsal-config.json"
            write_json(config_path, config)
            run(config_path, inventory_path, f"rehearsal-{token}", output / "pilot")
            verification = inspect(output / "pilot")
            write_json(output / "pilot/verification.json", verification)
            result["verification"] = verification
            with tempfile.TemporaryDirectory(prefix="paper2-artifact-negative-") as temp:
                altered = Path(temp) / "pilot"
                shutil.copytree(output / "pilot", altered)
                summary_path = altered / "summary.json"
                summary = json.loads(summary_path.read_text())
                summary["groups"][0]["completed"] += 1
                write_json(summary_path, summary)
                manifest_path = altered / "manifest.json"
                manifest = json.loads(manifest_path.read_text())
                manifest["summary.json"] = hashlib.sha256(summary_path.read_bytes()).hexdigest()
                write_json(manifest_path, manifest)
                try:
                    inspect(altered)
                except AssertionError as exc:
                    if "Summary mismatch" not in str(exc):
                        raise
                    result["altered_summary_rejected"] = True
                else:
                    raise AssertionError("Checker accepted altered summary.")
            result["status"] = "PASS"
    except BaseException:
        result["failure"] = traceback.format_exc()
        raise
    finally:
        errors = []
        for i, container in enumerate(containers, 1):
            try:
                logs = subprocess.run(["docker", "logs", container], capture_output=True, text=True, timeout=15)
                (output / f"container-node{i}.log").write_text(logs.stdout + logs.stderr)
                command(["docker", "rm", "-f", container])
            except Exception as exc:
                errors.append(str(exc))
        if errors:
            result["status"] = "FAIL"
            result["cleanup_errors"] = errors
        result["containers_created"] = len(containers)
        result["containers_removed"] = len(containers) - len(errors)
        subprocess.run(["docker", "image", "rm", image], capture_output=True, timeout=30)
        write_json(output / "rehearsal-report.json", result)
        if errors:
            raise RuntimeError("Owned container cleanup failed.")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(rehearse(args.bundle, args.output_dir), indent=2))
