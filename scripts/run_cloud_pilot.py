"""Default is an offline preparation check. --execute starts only approved targets."""
import argparse
import asyncio
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import traceback

from cloud_transport import (load_inventory, ObservedProcess, RemoteNode, supervisor,
                             Tunnel, validate_run_id)
from local_nodes_service import rpc, share_digest, validate_bundle
from run_local_nodes import (collect, decisions_for, digest, make_plan, Recorder,
                             SCENARIOS, summarize, write_json)

ROOT = Path(__file__).resolve().parents[1]
NODE_FILES = ("cloud_custodian.py", "local_nodes_service.py", "threshold_rule.py")


def load_pilot(path):
    config = json.loads(Path(path).read_text())
    if config.get("schema") != "paper2-cloud-pilot/1" or config.get("evidence_level") != "cloud-pilot-only":
        raise ValueError("Only the explicitly bounded cloud pilot is supported.")
    if config.get("committees") not in ([5], [9]):
        raise ValueError("One five- or nine-node committee per inventory.")
    for key in ("seed", "cycles", "calibration_requests", "heldout_requests", "deadline_ms",
                "request_interval_ms", "hard_timeout_seconds"):
        if type(config.get(key)) is not int or config[key] < 1:
            raise ValueError(f"Invalid integer: {key}")
    if config["cycles"] > 10 or not 10 <= config["hard_timeout_seconds"] <= 7200:
        raise ValueError("Pilot cycles/lifetime out of bounds.")
    if (not config["scenarios"] or len(set(config["scenarios"])) != len(config["scenarios"])
            or any(s not in SCENARIOS for s in config["scenarios"])):
        raise ValueError("Unknown or repeated scenario.")
    if "process_restart" in config["scenarios"] and config["heldout_requests"] < 16:
        raise ValueError("Restart requires at least 16 held-out requests.")
    return config


def verify_metadata(info, node, remote_run):
    expected = {name: digest(ROOT / "scripts" / name) for name in NODE_FILES}
    if (info.get("alive") is not True or info.get("node") != node["id"]
            or info.get("run_id") != remote_run or info.get("port") != node["service_port"]
            or info.get("source_sha256") != expected
            or not info.get("host_identity") or not info.get("start_ticks")):
        raise ValueError("Remote identity/source/readiness mismatch.")


async def probe(node):
    request = "transport-health"
    share = {"x": node.node_id, "y": "17"}
    await rpc(node, {"op": "prepare", "request": request, "nonce": "health",
                     "shares": {"probe": share}, "fault": {"kind": "ok", "delay_ms": 0}}, 3)
    response = await rpc(node, {"op": "release", "request": request, "nonce": "health"}, 3)
    validate_bundle(response, node.node_id, request, "health",
                    {"probe": share_digest(request, "health", "probe", share)})
    return response


async def remote_call(*args):
    task = asyncio.create_task(asyncio.to_thread(supervisor, *args))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        # Finish the bounded SSH command before cleanup to avoid start/stop races.
        await task
        raise


async def open_tunnel(inventory, target, log_path):
    task = asyncio.create_task(asyncio.to_thread(Tunnel, inventory, target, log_path))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        tunnel = await task
        await asyncio.to_thread(tunnel.close)
        raise


async def execute(config, inventory, run_id, out, recorder):
    n = config["committees"][0]
    for cycle in range(config["cycles"]):
        remote_run = f"{run_id}-c{cycle}"
        nodes, tunnels, owned = [], [], []
        cleanup_errors = []
        try:
            for target in inventory["nodes"]:
                # Register ownership before start: a lost SSH reply can still leave a child.
                owned.append(target)
                info = await remote_call(inventory, target, remote_run, "start",
                                         config["hard_timeout_seconds"])
                verify_metadata(info, target, remote_run)
                recorder.log("remote_events", {"event": "start", "cycle": cycle, "metadata": info})
                tunnel = await open_tunnel(inventory, target,
                                           out / f"ssh-c{cycle}-node{target['id']}.log")
                tunnels.append(tunnel)
                node = RemoteNode(target["id"], tunnel.port, ObservedProcess(info["pid"]), info)
                nodes.append(node)
                recorder.log("remote_events", {"event": "transport_health", "cycle": cycle,
                                               "node": target["id"], "response": await probe(node)})
            if inventory["mode"] == "remote-pilot":
                if len({node.metadata["host_identity"] for node in nodes}) != n:
                    raise ValueError("Remote hosts do not have distinct machine/boot identities.")
            plan = make_plan(config)
            for scenario in config["scenarios"]:
                condition = f"cycle{cycle}-n{n}-{scenario}"
                items = [p for p in plan if p["condition"] == condition]
                counts = []
                for item in items:
                    if item["phase"] == "calibration":
                        before = asyncio.get_running_loop().time()
                        counts.append(await collect(config, item, nodes, [], recorder))
                        await asyncio.sleep(max(0, config["request_interval_ms"] / 1000
                                                - (asyncio.get_running_loop().time() - before)))
                decisions = decisions_for(condition, n, counts)
                recorder.log("calibration", {"condition": condition, "counts": counts})
                for decision in decisions:
                    recorder.log("decisions", decision)
                for item in items:
                    if item["phase"] != "heldout":
                        continue
                    if scenario == "process_restart":
                        index = config["heldout_requests"] // 3
                        if item["index"] == index:
                            info = await remote_call(inventory, inventory["nodes"][0],
                                                     remote_run, "stop", config["hard_timeout_seconds"])
                            if info["alive"]:
                                raise ValueError("Injected process stop did not complete.")
                            recorder.log("remote_events", {"event": "injected_exit", "cycle": cycle,
                                "condition": condition, "request": item["request"], "metadata": info})
                        if item["index"] == index + 4:
                            old = nodes[0].metadata
                            info = await remote_call(inventory, inventory["nodes"][0],
                                                     remote_run, "start", config["hard_timeout_seconds"])
                            verify_metadata(info, inventory["nodes"][0], remote_run)
                            if (info["pid"], info["start_ticks"]) == (old["pid"], old["start_ticks"]):
                                raise ValueError("Recovery did not create a new process.")
                            nodes[0].process = ObservedProcess(info["pid"])
                            nodes[0].metadata = info
                            recorder.log("remote_events", {"event": "recovery", "cycle": cycle,
                                "condition": condition, "request": item["request"], "metadata": info})
                            await probe(nodes[0])
                    before = asyncio.get_running_loop().time()
                    await collect(config, item, nodes, decisions, recorder)
                    await asyncio.sleep(max(0, config["request_interval_ms"] / 1000
                                            - (asyncio.get_running_loop().time() - before)))
                print(f"{condition}: finished", flush=True)
        finally:
            for target in reversed(owned):
                try:
                    info = await remote_call(inventory, target, remote_run,
                                             "stop", config["hard_timeout_seconds"])
                    if info["alive"]:
                        raise ValueError("Remote process remains alive.")
                    recorder.log("remote_events", {"event": "cleanup", "cycle": cycle,
                                                   "node": target["id"], "metadata": info})
                    logs = await remote_call(inventory, target, remote_run,
                                             "logs", config["hard_timeout_seconds"])
                    write_json(out / f"server-c{cycle}-node{target['id']}.json", logs)
                except Exception as exc:
                    cleanup_errors.append(f"node{target['id']}: {exc}")
            for tunnel in tunnels:
                await asyncio.to_thread(tunnel.close)
                recorder.log("remote_events", {"event": "tunnel_closed", "cycle": cycle,
                                               "pid": tunnel.process.pid,
                                               "returncode": tunnel.process.returncode})
            if cleanup_errors:
                recorder.log("remote_events", {"event": "cleanup_failed", "details": cleanup_errors})
                raise RuntimeError("Cleanup failed; inspect retained remote_events.jsonl.")


def run(config_path, inventory_path, run_id, out):
    validate_run_id(run_id)
    if len(run_id) > 48:
        raise ValueError("Pilot run ID must leave room for cycle suffixes (max 48).")
    config = load_pilot(config_path)
    inventory = load_inventory(inventory_path, execute=True)
    if len(inventory["nodes"]) != config["committees"][0]:
        raise ValueError("Inventory/committee mismatch.")
    if inventory["mode"] == "local-ssh-rehearsal":
        config["evidence_level"] = "local-ssh-rehearsal-only"
    out = Path(out).resolve()
    if out == ROOT or any(ROOT / p == out or ROOT / p in out.parents
                          for p in ("results", "results_seeds")):
        raise ValueError("Cannot write into frozen results.")
    out.mkdir(parents=True, exist_ok=False)
    recorder = Recorder(out)
    status = "FAIL"
    frozen = {str(p.relative_to(ROOT)): digest(p) for folder in ("results", "results_seeds")
              for p in (ROOT / folder).rglob("*") if p.is_file()}
    write_json(out / "frozen_results_before.json", frozen)
    write_json(out / "config.json", config)
    safe_inventory = {k: v for k, v in inventory.items() if k not in ("key_file", "known_hosts")}
    write_json(out / "inventory.json", safe_inventory)
    plan = make_plan(config)
    for item in plan:
        recorder.log("plan", item)
    sources = sorted((ROOT / "scripts").glob("*cloud*.py")) + [
        ROOT / "scripts/threshold_rule.py", ROOT / "scripts/local_nodes_service.py",
        ROOT / "scripts/local_nodes_comparators.py", ROOT / "scripts/run_local_nodes.py",
        ROOT / "scripts/check_local_nodes.py", ROOT / "cloud/protocol.md"]
    write_json(out / "provenance.json", {
        "started_utc": datetime.now(timezone.utc).isoformat(), "run_id": run_id,
        "python": sys.version, "evidence_level": config["evidence_level"],
        "ssh_version": subprocess.run(["ssh", "-V"], capture_output=True, text=True,
                                     timeout=5, check=True).stderr.strip(),
        "transport": "OpenSSH pinned local forwarding; not raw TCP cloud latency",
        "code_sha256": {str(p.relative_to(ROOT)): digest(p) for p in sources},
        "original_config_sha256": digest(Path(config_path)),
        "inventory_sha256": digest(Path(inventory_path))})
    try:
        asyncio.run(asyncio.wait_for(execute(config, inventory, run_id, out, recorder),
                                     config["hard_timeout_seconds"]))
        groups = summarize(recorder.rows)
        write_json(out / "summary.json", {"status": "PASS",
                   "evidence_level": config["evidence_level"], "broadcast_requests": len(plan),
                   "arm_outcomes": len(recorder.rows), "groups": groups})
        with (out / "summary.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(groups[0]))
            writer.writeheader()
            writer.writerows(groups)
        if any(digest(ROOT / p) != value for p, value in frozen.items()):
            raise AssertionError("Frozen output changed.")
        status = "PASS"
    except BaseException:
        write_json(out / "failure.json", {"status": "FAIL", "traceback": traceback.format_exc()})
        raise
    finally:
        recorder.close()
        write_json(out / "run_status.json", {"status": status, "evidence_level": config["evidence_level"],
                   "finished_utc": datetime.now(timezone.utc).isoformat()})
        write_json(out / "manifest.json", {str(p.relative_to(out)): digest(p)
                   for p in out.rglob("*") if p.is_file()})
    print(f"PASS {config['evidence_level']}: {len(plan)} broadcasts. Independent check required.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "cloud/pilot.json")
    parser.add_argument("--inventory", type=Path, default=ROOT / "cloud/inventory.example.json")
    parser.add_argument("--run-id", default="pilot-20261116-a")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    config = load_pilot(args.config)
    inventory = load_inventory(args.inventory, execute=False)
    validate_run_id(args.run_id)
    if not args.execute:
        try:
            load_inventory(args.inventory, execute=True)
            readiness = "targets configured; actual author permission still required"
        except ValueError as exc:
            readiness = f"BLOCKED: {exc}"
        print(json.dumps({"network_connections": 0, "resources_provisioned": 0,
                         "nodes": len(inventory["nodes"]), "mode": inventory["mode"],
                         "readiness": readiness, "evidence_level": config["evidence_level"]}, indent=2))
        return
    if args.output_dir is None:
        parser.error("--execute requires a NEW --output-dir.")
    run(args.config, args.inventory, args.run_id, args.output_dir)


if __name__ == "__main__":
    main()
