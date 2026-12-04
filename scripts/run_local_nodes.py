"""Run the prespecified local engineering preflight without touching results/."""
import argparse
import asyncio
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
from random import Random
import subprocess
import sys
import time
import traceback

from local_nodes_comparators import calibrated, eq12, risk_score
from local_nodes_service import Node, rpc, share_digest, validate_bundle
import threshold_rule as rule

ROOT = Path(__file__).resolve().parents[1]
SCENARIOS = ("healthy", "omission", "slow", "burst", "invalid_share",
             "duplicate_identity", "process_restart")
METHODS = ("calibrated", "fixed5_component", "tt_eq12_matched_policy")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stable(*parts):
    material = json.dumps(parts, separators=(",", ":")).encode()
    return int.from_bytes(hashlib.sha256(material).digest(), "big")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def load_config(path):
    config = json.loads(path.read_text())
    if config["schema"] != "paper2-local-nodes/1":
        raise ValueError("Unsupported configuration schema.")
    if config["evidence_level"] != "local-preflight-only":
        raise ValueError("This runner only supports local preflight.")
    for key in ("seed", "cycles", "calibration_requests", "heldout_requests",
                "deadline_ms", "hard_timeout_seconds"):
        if type(config[key]) is not int or config[key] < 1:
            raise ValueError(f"Invalid configuration: {key}")
    if (not config["committees"] or len(set(config["committees"])) != len(config["committees"])
            or any(type(n) is not int or n < 5 for n in config["committees"])):
        raise ValueError("Unique committees of at least five are required.")
    if (not config["scenarios"] or len(set(config["scenarios"])) != len(config["scenarios"])
            or any(s not in SCENARIOS for s in config["scenarios"])):
        raise ValueError("Invalid scenarios.")
    if "process_restart" in config["scenarios"] and config["heldout_requests"] < 16:
        raise ValueError("Restart needs at least 16 held-out requests.")
    return config


def make_plan(config):
    plan = []
    for cycle in range(config["cycles"]):
        for n in config["committees"]:
            for scenario in config["scenarios"]:
                condition = f"cycle{cycle}-n{n}-{scenario}"
                for phase, count in (("calibration", config["calibration_requests"]),
                                     ("heldout", config["heldout_requests"])):
                    for index in range(count):
                        request = f"{condition}-{phase}-{index}"
                        faults = {}
                        for node in range(1, n + 1):
                            rng = Random(stable(config["seed"], request, node, "fault"))
                            fault = {"kind": "ok", "delay_ms": rng.randint(2, 5)}
                            draw = rng.random()
                            if scenario == "omission" and draw < .2:
                                fault["kind"] = "omission"
                            if scenario == "slow" and draw < .3:
                                fault["delay_ms"] = math.ceil(config["deadline_ms"] * 1.5)
                            if scenario == "burst" and index % 8 < 2 and node <= math.ceil(n / 2):
                                fault["kind"] = "omission"
                            if scenario in ("invalid_share", "duplicate_identity") and node == 1 and index % 4 == 0:
                                fault["kind"] = scenario
                            faults[str(node)] = fault
                        plan.append({"condition": condition, "cycle": cycle, "n": n,
                                     "scenario": scenario, "phase": phase, "index": index,
                                     "request": request,
                                     "nonce": f"{stable(config['seed'], request, 'nonce'):064x}",
                                     "faults": faults})
    return plan


class Recorder:
    def __init__(self, out):
        self.out = out
        self.handles = {}
        self.rows = []

    def log(self, name, value):
        if name not in self.handles:
            self.handles[name] = (self.out / f"{name}.jsonl").open("w")
        self.handles[name].write(json.dumps(value, sort_keys=True) + "\n")
        self.handles[name].flush()

    def close(self):
        for handle in self.handles.values():
            handle.close()


def decisions_for(condition, n, counts):
    decisions = []
    for context, risk in zip(rule.CONTEXT_ORDER, (0, .5, 1)):
        selected = calibrated(context, n, counts)
        rho = risk_score([risk] * 5, [risk] * 5)
        thresholds = {"calibrated": selected["threshold"],
                      "fixed5_component": 5,
                      "tt_eq12_matched_policy": eq12(n, selected["minimum"], rho,
                                                     high=context == "high")}
        for method in METHODS:
            decisions.append({"condition": condition, "context": context, "method": method,
                              "arm": f"{context}:{method}", "n": n,
                              "threshold": thresholds[method], "minimum": selected["minimum"],
                              "p_min": selected["p_min"],
                              "calibration": selected if method == "calibrated" else None,
                              "rho": rho if method == "tt_eq12_matched_policy" else None})
    return decisions


def material_for(config, item, decisions):
    n, request = item["n"], item["request"]
    bundles = {node: {} for node in range(1, n + 1)}
    secrets = {}
    if item["phase"] == "calibration":
        value = stable(config["seed"], request, "probe") % rule.FIELD_PRIME
        for node in bundles:
            bundles[node]["probe"] = {"x": node, "y": str(value)}
    else:
        for decision in decisions:
            if decision["threshold"] is None:
                continue
            arm = decision["arm"]
            secret = stable(config["seed"], request, arm, "secret") % rule.FIELD_PRIME
            secrets[arm] = str(secret)
            shares = rule.share_secret(secret, n, decision["threshold"],
                                       Random(stable(config["seed"], request, arm, "polynomial")))
            for node, value in shares.items():
                bundles[node][arm] = {"x": node, "y": str(value)}
    return bundles, secrets


async def collect(config, item, nodes, decisions, recorder):
    bundles, secrets = material_for(config, item, decisions)
    request, nonce = item["request"], item["nonce"]
    expected = {node: {arm: share_digest(request, nonce, arm, share)
                       for arm, share in bundle.items()} for node, bundle in bundles.items()}

    async def prepare(node):
        try:
            result = await rpc(node, {"op": "prepare", "request": request, "nonce": nonce,
                                      "shares": bundles[node.node_id],
                                      "fault": item["faults"][str(node.node_id)]}, 1)
            if result.get("ok") is not True or result.get("node") != node.node_id:
                raise ValueError("Prepare acknowledgement mismatch.")
            return "ok"
        except (OSError, ValueError, ConnectionError, asyncio.TimeoutError) as exc:
            return type(exc).__name__

    prepared = await asyncio.gather(*(prepare(node) for node in nodes))
    recorder.log("requests", {**{k: v for k, v in item.items() if k != "faults"},
                              "secrets": secrets, "prepared": prepared})
    start = time.monotonic()
    deadline = start + config["deadline_ms"] / 1000
    available = {d["arm"]: {} for d in decisions if d["threshold"] is not None}
    completion = {}
    valid_nodes = set()

    async def release(node):
        event = {"request": request, "condition": item["condition"], "phase": item["phase"],
                 "node": node.node_id, "pid": node.process.pid,
                 "fault": item["faults"][str(node.node_id)],
                 "prepare_status": prepared[node.node_id - 1],
                 "expected": expected[node.node_id], "response": None, "valid": False}
        try:
            response = await rpc(node, {"op": "release", "request": request, "nonce": nonce},
                                 max(.000001, deadline - time.monotonic()))
            event["response"] = response
            shares = validate_bundle(response, node.node_id, request, nonce, expected[node.node_id])
            checked = time.monotonic()
            event["elapsed_ms"] = (checked - start) * 1000
            if checked > deadline:
                event["status"] = "late"
            else:
                event["status"], event["valid"] = "valid", True
                valid_nodes.add(node.node_id)
                for decision in decisions:
                    arm, threshold = decision["arm"], decision["threshold"]
                    if threshold is None:
                        continue
                    available[arm][node.node_id] = int(shares[arm]["y"])
                    if len(available[arm]) == threshold:
                        recovered = rule.reconstruct_secret(available[arm], threshold)
                        finished = time.monotonic()
                        if recovered != int(secrets[arm]):
                            raise AssertionError("Reconstruction mismatch.")
                        completion[arm] = {
                            "threshold_arrival_ms": event["elapsed_ms"],
                            "finished_ms": (finished - start) * 1000,
                            "completed": finished <= deadline,
                            "used_nodes": sorted(available[arm])}
        except asyncio.TimeoutError:
            event["status"] = "timeout"
        except ValueError as exc:
            event["status"], event["detail"] = "invalid", str(exc)
        except (OSError, ConnectionError) as exc:
            event["status"], event["detail"] = "transport_error", type(exc).__name__
        event.setdefault("elapsed_ms", (time.monotonic() - start) * 1000)
        recorder.log("node_events", event)

    await asyncio.gather(*(release(node) for node in nodes))
    if item["phase"] == "heldout":
        for decision in decisions:
            arm, threshold = decision["arm"], decision["threshold"]
            row = {k: item[k] for k in ("condition", "cycle", "n", "scenario", "request")}
            row.update({k: decision[k] for k in ("context", "method", "arm", "threshold", "minimum")})
            row.update({"rejected": threshold is None,
                        "policy_violation": threshold is not None and threshold < decision["minimum"],
                        "responders": len(valid_nodes), "completed": None if threshold is None else False,
                        "threshold_arrival_ms": None, "finished_ms": None, "used_nodes": []})
            row.update(completion.get(arm, {}))
            recorder.rows.append(row)
            recorder.log("outcomes", row)
    return len(valid_nodes)


def summarize(rows):
    grouped = {}
    for row in rows:
        key = (row["condition"], row["context"], row["method"])
        group = grouped.setdefault(key, {k: row[k] for k in
                                        ("condition", "cycle", "n", "scenario", "context", "method",
                                         "threshold", "minimum", "policy_violation")})
        group.setdefault("requests", 0)
        group.setdefault("rejected", 0)
        group.setdefault("completed", 0)
        group["requests"] += 1
        group["rejected"] += row["rejected"]
        group["completed"] += row["completed"] is True
    for group in grouped.values():
        group["selected"] = group["requests"] - group["rejected"]
        group["completion_among_selected"] = (group["completed"] / group["selected"]
                                               if group["selected"] else None)
    return list(grouped.values())


async def experiment(config, plan, recorder):
    nodes = []
    all_nodes = []
    try:
        for cycle in range(config["cycles"]):
            for n in config["committees"]:
                nodes = []
                for i in range(1, n + 1):
                    node = Node.start(i)
                    nodes.append(node)
                    all_nodes.append(node)
                    recorder.log("process_events", {"event": "start", "cycle": cycle, "n": n,
                                                      "node": node.node_id, "pid": node.process.pid,
                                                      "port": node.port, "alive": node.process.is_alive()})
                for scenario in config["scenarios"]:
                    condition = f"cycle{cycle}-n{n}-{scenario}"
                    items = [p for p in plan if p["condition"] == condition]
                    counts = []
                    for item in items:
                        if item["phase"] == "calibration":
                            counts.append(await collect(config, item, nodes, [], recorder))
                    decisions = decisions_for(condition, n, counts)
                    recorder.log("calibration", {"condition": condition, "counts": counts})
                    for decision in decisions:
                        recorder.log("decisions", decision)
                    for item in items:
                        if item["phase"] != "heldout":
                            continue
                        if scenario == "process_restart":
                            kill_index = config["heldout_requests"] // 3
                            if item["index"] == kill_index:
                                nodes[0].stop(force=True)
                                recorder.log("process_events", {"event": "injected_exit",
                                    "request": item["request"], "condition": condition,
                                    "node": 1, "pid": nodes[0].process.pid,
                                    "alive": nodes[0].process.is_alive()})
                            if item["index"] == kill_index + 4:
                                nodes[0] = Node.start(1, port=nodes[0].port)
                                all_nodes.append(nodes[0])
                                recorder.log("process_events", {"event": "recovery",
                                    "request": item["request"], "condition": condition,
                                    "node": 1, "pid": nodes[0].process.pid,
                                    "alive": nodes[0].process.is_alive()})
                        await collect(config, item, nodes, decisions, recorder)
                    print(f"{condition}: calibrated thresholds "
                          + str({d['context']: d['threshold'] for d in decisions
                                 if d['method'] == 'calibrated'}), flush=True)
                for node in nodes:
                    node.stop()
                nodes = []
    finally:
        for node in all_nodes:
            node.stop()
            recorder.log("process_events", {"event": "cleanup", "node": node.node_id,
                                             "pid": node.process.pid,
                                             "alive": node.process.is_alive(),
                                             "exitcode": node.process.exitcode})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config/local_nodes_preflight.json")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    config = load_config(args.config)
    out = args.output_dir.resolve()
    if out == ROOT or ROOT / "results" == out or ROOT / "results" in out.parents:
        parser.error("Frozen results/ cannot be used as an output directory.")
    out.mkdir(parents=True, exist_ok=False)
    write_json(out / "config.json", config)
    plan = make_plan(config)
    with (out / "plan.jsonl").open("w") as handle:
        for item in plan:
            handle.write(json.dumps(item, sort_keys=True) + "\n")
    sources = [*sorted((ROOT / "scripts").glob("*local_nodes*.py")),
               ROOT / "scripts/threshold_rule.py", ROOT / "docs/local_nodes_protocol.md",
               ROOT / "tests/test_local_nodes.py", args.config.resolve()]
    frozen_files = [p for folder in ("results", "results_seeds")
                    for p in (ROOT / folder).rglob("*") if p.is_file()]
    frozen = {str(p.relative_to(ROOT)): digest(p) for p in frozen_files}
    write_json(out / "frozen_results_before.json", frozen)
    git = lambda *a: subprocess.check_output(["git", *a], cwd=ROOT, text=True).strip()
    write_json(out / "provenance.json", {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "python": sys.version, "executable": sys.executable, "platform": platform.platform(),
        "command": sys.argv, "git_head": git("rev-parse", "HEAD"),
        "git_status": git("status", "--short"), "coordinator_pid": os.getpid(),
        "machine": platform.machine(), "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "code_sha256": {str(p.relative_to(ROOT)): digest(p) for p in sources},
        "source_doi": "10.3390/electronics15122646",
        "source_pdf_sha256": "9f59978a8a8772de19807469753ce09ab8f6197f8e4a1d0226e035a0602a0a42",
        "source_scope": "Eq. (8), Eq. (12), Table 5; not complete APCS",
        "evidence_level": config["evidence_level"]})
    recorder = Recorder(out)
    status = "FAIL"
    try:
        asyncio.run(asyncio.wait_for(experiment(config, plan, recorder),
                                     config["hard_timeout_seconds"]))
        if any(not p.is_file() or digest(p) != frozen[str(p.relative_to(ROOT))] for p in frozen_files):
            raise AssertionError("Frozen result file changed.")
        groups = summarize(recorder.rows)
        summary = {"status": "PASS", "evidence_level": config["evidence_level"],
                   "conditions": len({x["condition"] for x in plan}),
                   "broadcast_requests": len(plan), "arm_outcomes": len(recorder.rows),
                   "groups": groups}
        write_json(out / "summary.json", summary)
        lines = ["# Local Multi-Process Preflight", "",
                 "Local execution only; independent artifact check is a separate step.",
                 "This is not a real multi-host or complete TrustTrade/APCS evaluation.", "",
                 f"- Conditions: {summary['conditions']}",
                 f"- Actual TCP broadcast requests: {len(plan)}",
                 f"- Held-out method/context outcomes: {len(recorder.rows)}",
                 "- Rejections have no completion outcome.",
                 "- No inferential confidence intervals are claimed.",
                 "- Detailed completion denominators and policy flags: `summary.csv`.", "",
                 "| Condition | Calibrated low | Calibrated middle | Calibrated high |",
                 "|---|---:|---:|---:|"]
        for condition in dict.fromkeys(g["condition"] for g in groups):
            selected = {g["context"]: g["threshold"] for g in groups
                        if g["condition"] == condition and g["method"] == "calibrated"}
            values = ["reject" if selected[c] is None else str(selected[c]) for c in rule.CONTEXT_ORDER]
            lines.append("| " + " | ".join([condition, *values]) + " |")
        (out / "summary.md").write_text("\n".join(lines) + "\n")
        with (out / "summary.csv").open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(groups[0]))
            writer.writeheader()
            writer.writerows(groups)
        status = "PASS"
        print(f"PASS local execution: {len(plan)} broadcasts, {len(recorder.rows)} arm outcomes.")
        print("Independent artifact check still required.")
    except BaseException:
        write_json(out / "failure.json", {"status": "FAIL", "traceback": traceback.format_exc()})
        raise
    finally:
        recorder.close()
        write_json(out / "run_status.json", {"status": status,
                   "finished_utc": datetime.now(timezone.utc).isoformat(),
                   "evidence_level": config["evidence_level"]})
        manifest = {p.name: digest(p) for p in out.iterdir() if p.is_file()}
        write_json(out / "manifest.json", manifest)


if __name__ == "__main__":
    main()
