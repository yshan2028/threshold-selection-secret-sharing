"""Linux, user-owned supervisor for the loopback-only synthetic share service."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
import sys
import time

from local_nodes_service import serve

FILES = ("cloud_custodian.py", "local_nodes_service.py", "threshold_rule.py")


def process_identity(pid):
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return {"start_ticks": fields[19], "alive": fields[0] != "Z"}
    except (FileNotFoundError, ProcessLookupError):
        return {"start_ticks": None, "alive": False}


def source_hashes():
    root = Path(__file__).resolve().parent
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in FILES}


class Ready:
    def __init__(self, path, node_id, run_id):
        self.path, self.node_id, self.run_id = path, node_id, run_id

    def send(self, port):
        machine = Path("/etc/machine-id").read_text().strip()
        boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
        value = {"node": self.node_id, "run_id": self.run_id, "pid": os.getpid(),
                 "port": port, **process_identity(os.getpid()),
                 "host_identity": hashlib.sha256(f"{machine}:{boot}".encode()).hexdigest(),
                 "hostname": __import__("socket").gethostname(),
                 "python": sys.version, "platform": platform.platform(),
                 "machine": platform.machine(), "logical_cpus": os.cpu_count(),
                 "source_sha256": source_hashes()}
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(value, sort_keys=True) + "\n")
        temporary.chmod(0o600)
        temporary.replace(self.path)

    def close(self):
        pass


def status(path):
    if not path.is_file():
        return {"alive": False}
    info = json.loads(path.read_text())
    identity = process_identity(info["pid"])
    info["alive"] = identity["alive"] and identity["start_ticks"] == info["start_ticks"]
    return info


def stop(path, run_id):
    info = status(path)
    if not info["alive"]:
        return info
    if info["run_id"] != run_id:
        raise ValueError("Refusing to stop a different run.")
    command = Path(f"/proc/{info['pid']}/cmdline").read_bytes().split(b"\0")
    if (b"serve" not in command or run_id.encode() not in command
            or str(Path(__file__).resolve()).encode() not in command):
        raise ValueError("Refusing to signal an unverified PID.")
    os.kill(info["pid"], signal.SIGTERM)
    for _ in range(100):
        if not status(path)["alive"]:
            return status(path)
        time.sleep(.05)
    if status(path)["alive"]:
        os.kill(info["pid"], signal.SIGKILL)
    for _ in range(100):
        if not status(path)["alive"]:
            return status(path)
        time.sleep(.05)
    raise RuntimeError("Owned custodian did not stop.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("start", "serve", "status", "stop", "logs"))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--node-id", type=int, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=24101)
    parser.add_argument("--max-seconds", type=int, default=1800)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", args.run_id):
        parser.error("Unsafe run ID.")
    if not 1 <= args.node_id <= 99 or not 1024 <= args.port <= 65535:
        parser.error("Invalid node or unprivileged port.")
    if not 10 <= args.max_seconds <= 7200:
        parser.error("Lifetime must be 10..7200 seconds.")
    if not Path("/proc/self/stat").exists():
        parser.error("This supervisor requires Linux /proc.")
    os.umask(0o077)
    args.state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = args.state_dir / "ready.json"
    if args.operation == "serve":
        ready = Ready(path, args.node_id, args.run_id)
        try:
            asyncio.run(asyncio.wait_for(serve(args.node_id, args.port, ready), args.max_seconds))
        except asyncio.TimeoutError:
            print("Custodian lifetime expired.", flush=True)
        return
    if args.operation == "logs":
        log = args.state_dir / "server.log"
        result = {"run_id": args.run_id, "node": args.node_id,
                  "tail": log.read_bytes()[-1048576:].decode(errors="replace") if log.exists() else ""}
    elif args.operation == "status":
        result = status(path)
    elif args.operation == "stop":
        result = stop(path, args.run_id)
    else:
        if status(path)["alive"]:
            raise RuntimeError("Run already has a live custodian; refusing reuse.")
        if path.exists():
            path.rename(args.state_dir / f"ready-{time.time_ns()}.json")
        command = [sys.executable, str(Path(__file__).resolve()), "serve",
                   "--run-id", args.run_id, "--node-id", str(args.node_id),
                   "--state-dir", str(args.state_dir), "--port", str(args.port),
                   "--max-seconds", str(args.max_seconds)]
        with (args.state_dir / "server.log").open("ab") as log:
            process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log,
                                       stderr=log, start_new_session=True)
        try:
            for _ in range(200):
                result = status(path)
                if result.get("pid") == process.pid and result["alive"]:
                    break
                if process.poll() is not None:
                    raise RuntimeError("Custodian exited before ready.")
                time.sleep(.05)
            else:
                raise TimeoutError("Custodian readiness timeout.")
        except BaseException:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
            raise
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
