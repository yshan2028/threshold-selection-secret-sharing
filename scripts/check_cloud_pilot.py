"""Independent replay for SSH pilot/rehearsal records; no remote connections."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
from random import Random

from check_local_nodes import bound, commitment, minimum, pmin, recover, seed
from run_local_nodes import digest

ROOT = Path(__file__).resolve().parents[1]
PRIME = 2**127 - 1
CONTEXTS = ("low", "middle", "high")
METHODS = ("calibrated", "fixed5_component", "tt_eq12_matched_policy")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def lines(out, name):
    return [json.loads(x) for x in (out / f"{name}.jsonl").read_text().splitlines()]


def inspect(out):
    out = Path(out)
    for name, expected in json.loads((out / "manifest.json").read_text()).items():
        require(digest(out / name) == expected, f"Artifact hash mismatch: {name}")
    state = json.loads((out / "run_status.json").read_text())
    require(state["status"] == "PASS", "Run did not pass.")
    config = json.loads((out / "config.json").read_text())
    inventory = json.loads((out / "inventory.json").read_text())
    level = ("local-ssh-rehearsal-only" if inventory["mode"] == "local-ssh-rehearsal"
             else "cloud-pilot-only")
    require(config["evidence_level"] == state["evidence_level"] == level, "Evidence label mismatch.")
    provenance = json.loads((out / "provenance.json").read_text())
    for path, expected in provenance["code_sha256"].items():
        require(digest(ROOT / path) == expected, f"Source changed since run: {path}")
    frozen = json.loads((out / "frozen_results_before.json").read_text())
    for path, expected in frozen.items():
        require(digest(ROOT / path) == expected, f"Frozen output changed: {path}")
    plans, requests = lines(out, "plan"), lines(out, "requests")
    events, decisions = lines(out, "node_events"), lines(out, "decisions")
    calibrations, outcomes = lines(out, "calibration"), lines(out, "outcomes")
    lifecycle = lines(out, "remote_events")
    n = config["committees"][0]
    expected_ids = {f"cycle{cycle}-n{n}-{s}-{phase}-{i}"
                    for cycle in range(config["cycles"]) for s in config["scenarios"]
                    for phase, count in (("calibration", config["calibration_requests"]),
                                         ("heldout", config["heldout_requests"]))
                    for i in range(count)}
    plan_by_id = {p["request"]: p for p in plans}
    require(len(plan_by_id) == len(plans) == len(expected_ids)
            and set(plan_by_id) == expected_ids, "Incomplete request plan.")
    require(len(requests) == len(plans) and {r["request"] for r in requests} == expected_ids,
            "Incomplete executed requests.")
    by_arm = {(d["condition"], d["arm"]): d for d in decisions}
    require(len(by_arm) == len(decisions) == config["cycles"] * len(config["scenarios"]) * 9,
            "Incomplete decisions.")
    grouped_events = defaultdict(list)
    for event in events:
        require(event["request"] in plan_by_id, "Unplanned node event.")
        grouped_events[event["request"]].append(event)
    valid_by_request, material = {}, {}
    statuses = Counter()
    for record in requests:
        request = record["request"]
        item = plan_by_id[request]
        nonce = item["nonce"]
        require(nonce == f"{seed(config['seed'], request, 'nonce'):064x}", "Nonce mismatch.")
        require(all(record[k] == item[k] for k in item if k != "faults"), "Request/plan mismatch.")
        shares = {node: {} for node in range(1, n + 1)}
        secrets = {}
        if item["phase"] == "calibration":
            value = seed(config["seed"], request, "probe") % PRIME
            for node in shares:
                shares[node]["probe"] = {"x": node, "y": str(value)}
        else:
            for context in CONTEXTS:
                for method in METHODS:
                    arm = f"{context}:{method}"
                    t = by_arm[(item["condition"], arm)]["threshold"]
                    if t is None:
                        continue
                    secret = seed(config["seed"], request, arm, "secret") % PRIME
                    secrets[arm] = str(secret)
                    rng = Random(seed(config["seed"], request, arm, "polynomial"))
                    coefficients = [secret] + [rng.randrange(PRIME) for _ in range(t - 1)]
                    for node in shares:
                        y = sum(a * pow(node, power, PRIME)
                                for power, a in enumerate(coefficients)) % PRIME
                        shares[node][arm] = {"x": node, "y": str(y)}
        require(record["secrets"] == secrets, "Secret mismatch.")
        material[request] = shares
        node_events = grouped_events[request]
        require(len(node_events) == n and {e["node"] for e in node_events} == set(shares),
                "Missing/duplicate custodian.")
        valid = []
        for event in node_events:
            node = event["node"]
            expected = {arm: commitment(request, nonce, arm, share)
                        for arm, share in shares[node].items()}
            rng = Random(seed(config["seed"], request, node, "fault"))
            fault = {"kind": "ok", "delay_ms": rng.randint(2, 5)}
            draw = rng.random()
            scenario, i = item["scenario"], item["index"]
            if scenario == "omission" and draw < .2:
                fault["kind"] = "omission"
            if scenario == "slow" and draw < .3:
                fault["delay_ms"] = math.ceil(config["deadline_ms"] * 1.5)
            if scenario == "burst" and i % 8 < 2 and node <= math.ceil(n / 2):
                fault["kind"] = "omission"
            if scenario in ("invalid_share", "duplicate_identity") and node == 1 and i % 4 == 0:
                fault["kind"] = scenario
            require(event["expected"] == expected and event["fault"] == item["faults"][str(node)] == fault,
                    "Material/fault mismatch.")
            response = event["response"]
            eligible = (isinstance(response, dict) and response.get("ok") is True
                        and type(response.get("node")) is int and response["node"] == node
                        and response.get("request") == request and response.get("nonce") == nonce
                        and response.get("shares") == shares[node]
                        and 0 <= event["elapsed_ms"] <= config["deadline_ms"])
            require(event["valid"] == eligible and (event["status"] == "valid") == eligible,
                    "Invalid response counted.")
            require(event["prepare_status"] == record["prepared"][node - 1], "Preparation mismatch.")
            if eligible:
                valid.append(event)
            statuses[event["status"]] += 1
        valid_by_request[request] = sorted(valid, key=lambda e: e["elapsed_ms"])
    require(len(events) == len(plans) * n, "Unexpected event count.")
    for calibration in calibrations:
        condition = calibration["condition"]
        items = [p for p in plans if p["condition"] == condition and p["phase"] == "calibration"]
        counts = [len(valid_by_request[p["request"]]) for p in items]
        require(counts == calibration["counts"] and len(counts) == config["calibration_requests"],
                "Calibration count mismatch.")
        for context in CONTEXTS:
            tmin = minimum(context, n)
            candidates = [t for t in range(tmin, n + 1)
                          if bound(sum(k >= t for k in counts), len(counts), n) >= pmin(context)]
            rho = {"low": 0, "middle": .525, "high": 1}[context]
            thresholds = {"calibrated": max(candidates) if candidates else None,
                          "fixed5_component": 5,
                          "tt_eq12_matched_policy": min(n, math.ceil(tmin + rho * (n - tmin))
                                                         + (context == "high"))}
            for method, threshold in thresholds.items():
                d = by_arm[(condition, f"{context}:{method}")]
                require(d["threshold"] == threshold and d["minimum"] == tmin,
                        "Threshold decision mismatch.")
    expected_arms = {(p["request"], f"{c}:{m}") for p in plans if p["phase"] == "heldout"
                     for c in CONTEXTS for m in METHODS}
    require(len(outcomes) == len(expected_arms)
            and {(r["request"], r["arm"]) for r in outcomes} == expected_arms,
            "Incomplete outcomes.")
    groups = {}
    for row in outcomes:
        request, arm = row["request"], row["arm"]
        item = plan_by_id[request]
        d = by_arm[(item["condition"], arm)]
        valid = valid_by_request[request]
        t = d["threshold"]
        require(row["threshold"] == t and row["responders"] == len(valid)
                and row["rejected"] == (t is None), "Outcome mismatch.")
        require(row["policy_violation"] == (t is not None and t < d["minimum"]),
                "Policy violation mismatch.")
        if t is None:
            require(row["completed"] is None and row["finished_ms"] is None, "Rejected completion.")
        elif len(valid) < t:
            require(row["completed"] is False and row["finished_ms"] is None, "Too few shares.")
        else:
            used = sorted(e["node"] for e in valid[:t])
            recovered = recover({node: int(material[request][node][arm]["y"]) for node in used})
            expected = seed(config["seed"], request, arm, "secret") % PRIME
            require(recovered == expected and row["used_nodes"] == used, "Independent recovery failed.")
            require(row["threshold_arrival_ms"] == valid[t - 1]["elapsed_ms"]
                    and row["finished_ms"] >= row["threshold_arrival_ms"]
                    and row["completed"] == (row["finished_ms"] <= config["deadline_ms"]),
                    "Completion timing mismatch.")
        key = (row["condition"], row["context"], row["method"])
        g = groups.setdefault(key, {k: row[k] for k in (
            "condition", "cycle", "n", "scenario", "context", "method",
            "threshold", "minimum", "policy_violation")})
        g["requests"] = g.get("requests", 0) + 1
        g["rejected"] = g.get("rejected", 0) + row["rejected"]
        g["completed"] = g.get("completed", 0) + (row["completed"] is True)
    for g in groups.values():
        g["selected"] = g["requests"] - g["rejected"]
        g["completion_among_selected"] = g["completed"] / g["selected"] if g["selected"] else None
    summary = json.loads((out / "summary.json").read_text())
    require(summary["status"] == "PASS" and summary["broadcast_requests"] == len(plans)
            and summary["arm_outcomes"] == len(outcomes)
            and summary["groups"] == list(groups.values()) and summary["evidence_level"] == level,
            "Summary mismatch.")
    order = {r["request"]: i for i, r in enumerate(requests)}
    for c in {p["condition"] for p in plans}:
        items = [p for p in plans if p["condition"] == c]
        require(max(order[p["request"]] for p in items if p["phase"] == "calibration")
                < min(order[p["request"]] for p in items if p["phase"] == "heldout"), "Phase leakage.")
    starts = [e for e in lifecycle if e["event"] == "start"]
    cleanup = [e for e in lifecycle if e["event"] == "cleanup"]
    require(len(starts) == len(cleanup) == config["cycles"] * n
            and all(not e["metadata"]["alive"] for e in cleanup), "Remote cleanup incomplete.")
    closed = [e for e in lifecycle if e["event"] == "tunnel_closed"]
    require(len(closed) == len(starts) and all(e["returncode"] is not None for e in closed),
            "Tunnel cleanup incomplete.")
    for cycle in range(config["cycles"]):
        observed = [e["metadata"] for e in starts if e["cycle"] == cycle]
        require({m["node"] for m in observed} == set(range(1, n + 1))
                and all(m["alive"] for m in observed), "Incomplete observed start.")
        for m in observed:
            for name, value in m["source_sha256"].items():
                require(provenance["code_sha256"][f"scripts/{name}"] == value,
                        "Remote source mismatch.")
        if level == "cloud-pilot-only":
            require(len({m["host_identity"] for m in observed}) == n, "Non-distinct remote hosts.")
    restart_count = 0
    for event in (e for e in lifecycle if e["event"] == "injected_exit"):
        old = event["metadata"]
        require(not old["alive"], "Injected exit not observed.")
        recovery = [e for e in lifecycle if e["event"] == "recovery"
                    and e["condition"] == event["condition"]]
        require(len(recovery) == 1, "Missing recovery.")
        new = recovery[0]["metadata"]
        require((new["pid"], new["start_ticks"]) != (old["pid"], old["start_ticks"])
                and new["alive"], "Not a fresh recovered process.")
        down = [p for p in plans if p["condition"] == event["condition"] and p["phase"] == "heldout"
                and config["heldout_requests"] // 3 <= p["index"] < config["heldout_requests"] // 3 + 4]
        require(len(down) == 4, "Wrong dead interval.")
        for p in down:
            e = next(e for e in grouped_events[p["request"]] if e["node"] == 1)
            require(not e["valid"] and e["pid"] == old["pid"] and e["prepare_status"] != "ok",
                    "Stopped process counted as a valid responder.")
        restart_count += 1
    expected_restarts = config["cycles"] if "process_restart" in config["scenarios"] else 0
    require(restart_count == expected_restarts, "Missing restart scenario.")
    return {"status": "PASS", "evidence_level": level, "broadcast_requests": len(plans),
            "node_events": len(events), "arm_outcomes": len(outcomes),
            "restarts": restart_count, "tunnels_closed": len(closed),
            "node_status_counts": dict(statuses), "frozen_files_unchanged": len(frozen),
            "limitation": "Artifact replay, not an independent network rerun or production/security certification."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    result = inspect(args.output_dir)
    target = args.output_dir / "verification.json"
    if target.exists():
        require(json.loads(target.read_text()) == result, "Existing verification differs.")
    else:
        target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
