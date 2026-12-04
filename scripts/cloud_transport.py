"""Pinned OpenSSH transport. Importing or validating never opens a connection."""
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import socket
import subprocess
import time
from dataclasses import dataclass


def validate_run_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
        raise ValueError("Run ID must be 1..64 safe characters.")
    return value


def load_inventory(path, execute=False):
    data = json.loads(Path(path).read_text())
    if data.get("schema") != "paper2-ssh-inventory/1":
        raise ValueError("Unknown inventory schema.")
    if data.get("mode") not in ("remote-pilot", "local-ssh-rehearsal"):
        raise ValueError("Invalid inventory mode.")
    nodes = data["nodes"]
    if len(nodes) not in (5, 9) or [n["id"] for n in nodes] != list(range(1, len(nodes) + 1)):
        raise ValueError("Need five or nine ordered unique node IDs.")
    addresses = set()
    for node in nodes:
        host = node["host"]
        if (not isinstance(host, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}", host)
                or not re.fullmatch(r"[a-z_][a-z0-9_-]{0,31}", node["user"]) or node["user"] == "root"):
            raise ValueError("Invalid hostname or non-root account.")
        root = PurePosixPath(node["root"])
        if (not root.is_absolute() or ".." in root.parts
                or not re.fullmatch(r"/[A-Za-z0-9_./-]+", str(root))
                or root.parts[:3] != ("/", "home", node["user"]) or len(root.parts) < 4):
            raise ValueError("Remote root must be a safe absolute POSIX path.")
        for key in ("ssh_port", "service_port"):
            if type(node[key]) is not int or not 1024 <= node[key] <= 65535:
                if not (key == "ssh_port" and type(node[key]) is int and node[key] == 22):
                    raise ValueError("Invalid port.")
        address = (host, node["ssh_port"])
        if address in addresses:
            raise ValueError("Duplicate SSH endpoint.")
        addresses.add(address)
        if data["mode"] == "local-ssh-rehearsal" and host != "127.0.0.1":
            raise ValueError("Local rehearsal may contact only 127.0.0.1.")
        if data["mode"] == "remote-pilot":
            try:
                if ipaddress.ip_address(host).is_loopback:
                    raise ValueError("Remote pilot cannot use loopback.")
            except ValueError:
                if host in ("localhost", "127.0.0.1") or host.startswith("127."):
                    raise ValueError("Remote pilot cannot use loopback.")
    if data["mode"] == "remote-pilot" and len({n["host"] for n in nodes}) != len(nodes):
        raise ValueError("Remote pilot needs distinct host addresses.")
    if execute:
        if data["mode"] == "remote-pilot":
            if data.get("authorised_for_remote") is not True:
                raise ValueError("Explicit remote target authorisation is required.")
            if (data.get("provider") in (None, "", "UNSELECTED")
                    or data.get("region") in (None, "", "UNSELECTED")
                    or type(data.get("cost_cap_usd")) not in (int, float)
                    or not 0 < data["cost_cap_usd"] < float("inf")):
                raise ValueError("Select provider, region and a finite approved budget cap.")
        for key in ("key_file", "known_hosts"):
            file = Path(data[key])
            if not file.is_absolute() or not file.is_file() or file.stat().st_size == 0:
                raise ValueError(f"Missing absolute {key} file.")
        if Path(data["key_file"]).stat().st_mode & 0o077:
            raise ValueError("SSH private key must not be group/world accessible.")
    return data


def ssh_arguments(inventory, node, read_stdin=False):
    return ["ssh", "-F", "/dev/null", "-T", *([] if read_stdin else ["-n"]),
            "-p", str(node["ssh_port"]),
            "-i", inventory["key_file"], "-o", "BatchMode=yes",
            "-o", "StrictHostKeyChecking=yes", "-o", "IdentitiesOnly=yes",
            "-o", f"UserKnownHostsFile={inventory['known_hosts']}",
            "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ExitOnForwardFailure=yes",
            "-o", "ConnectTimeout=5", "-o", "ConnectionAttempts=1",
            "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=2",
            "-o", "ControlMaster=no", "-o", "ControlPath=none"]


def supervisor(inventory, node, run_id, operation, lifetime):
    validate_run_id(run_id)
    args = ["python3", f"{node['root']}/scripts/cloud_custodian.py", operation,
            "--run-id", run_id, "--node-id", str(node["id"]),
            "--state-dir", f"{node['root']}/state/{run_id}/node{node['id']}",
            "--port", str(node["service_port"]), "--max-seconds", str(lifetime)]
    result = subprocess.run([*ssh_arguments(inventory, node), f"{node['user']}@{node['host']}",
                             shlex.join(args)], capture_output=True, text=True, timeout=25)
    if result.returncode:
        raise RuntimeError(f"SSH {operation} failed for node {node['id']}: {result.stderr.strip()}")
    return json.loads(result.stdout)


@dataclass
class ObservedProcess:
    """Observed remote PID used by the existing collector, not a local PID."""
    pid: int


@dataclass
class RemoteNode:
    """Collector adapter: local port is an authenticated forward to this node."""
    node_id: int
    port: int
    process: ObservedProcess
    metadata: dict


class Tunnel:
    def __init__(self, inventory, node, log_path):
        self.process = None
        self.log = None
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        self.log = Path(log_path).open("ab")
        args = [*ssh_arguments(inventory, node), "-N", "-L",
                f"127.0.0.1:{self.port}:127.0.0.1:{node['service_port']}",
                f"{node['user']}@{node['host']}"]
        try:
            self.process = subprocess.Popen(args, stdin=subprocess.DEVNULL,
                                            stdout=self.log, stderr=self.log)
            for _ in range(120):
                if self.process.poll() is not None:
                    raise RuntimeError("SSH tunnel exited; inspect tunnel log.")
                try:
                    with socket.create_connection(("127.0.0.1", self.port), timeout=.05):
                        return
                except OSError:
                    time.sleep(.05)
            raise TimeoutError("Tunnel did not listen.")
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(5)
        if self.log is not None:
            self.log.close()
