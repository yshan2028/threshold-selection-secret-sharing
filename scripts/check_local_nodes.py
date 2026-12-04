"""Independently replay retained local preflight artifacts, not network timing."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
from random import Random
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
PRIME = 2**127 - 1
METHODS = ("calibrated", "fixed5_component", "tt_eq12_matched_policy")
CONTEXTS = ("low", "middle", "high")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_lines(out, name):
    return [json.loads(line) for line in (out / f"{name}.jsonl").read_text().splitlines()]


def seed(*parts):
    return int.from_bytes(hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).digest(), "big")


def commitment(request, nonce, arm, share):
    raw = (json.dumps([request, nonce, arm, share],
                      sort_keys=True, separators=(",", ":")) + "\n").encode()
    return hashlib.sha256(raw).hexdigest()


def bound(successes, trials, n):
    z = NormalDist().inv_cdf(1 - .05 / (n - 1))
    p, z2 = successes / trials, z * z
    return max(0, min(1, (p + z2 / (2 * trials)
                         - z * math.sqrt(p * (1 - p) / trials + z2 / (4 * trials**2)))
                         / (1 + z2 / trials)))


def minimum(context, n):
    return {"low": 2, "middle": math.ceil(.6 * n), "high": math.ceil(.8 * n)}[context]


def pmin(context):
    return {"low": .8, "middle": .9, "high": .95}[context]


def recover(points):
    value = 0
    for x, y in points.items():
        numerator, denominator = 1, 1
        for other in points:
            if x != other:
                numerator = numerator * (-other) % PRIME
                denominator = denominator * (x - other) % PRIME
        value = (value + y * numerator * pow(denominator, -1, PRIME)) % PRIME
    return value


def inspect(out):
    for name, expected in json.loads((out / "manifest.json").read_text()).items():
        require(sha(out / name) == expected, f"Artifact hash mismatch: {name}")
    require(json.loads((out / "run_status.json").read_text())["status"] == "PASS", "Failed run.")
    config = json.loads((out / "config.json").read_text())
    provenance = json.loads((out / "provenance.json").read_text())
    require(config["evidence_level"] == provenance["evidence_level"] == "local-preflight-only",
            "Evidence level mismatch.")
    for path, expected in provenance["code_sha256"].items():
        require(sha(ROOT / path) == expected, f"Code/config changed since run: {path}")
    frozen = json.loads((out / "frozen_results_before.json").read_text())
    for path, expected in frozen.items():
        require(sha(ROOT / path) == expected, f"Frozen result changed: {path}")
    current_frozen = {str(p.relative_to(ROOT)) for folder in ("results", "results_seeds")
                      for p in (ROOT / folder).rglob("*") if p.is_file()}
    require(current_frozen == set(frozen), "Frozen output file set changed.")
    plans = read_lines(out, "plan")
    requests = read_lines(out, "requests")
    events = read_lines(out, "node_events")
    decisions = read_lines(out, "decisions")
    outcomes = read_lines(out, "outcomes")
    calibrations = read_lines(out, "calibration")
    lifecycle = read_lines(out, "process_events")
    summary = json.loads((out / "summary.json").read_text())
    plan_by_id = {p["request"]: p for p in plans}
    require(len(plan_by_id) == len(plans), "Duplicate request ID in plan.")
    expected_ids = {f"cycle{cycle}-n{n}-{scenario}-{phase}-{i}"
                    for cycle in range(config["cycles"]) for n in config["committees"]
                    for scenario in config["scenarios"]
                    for phase, count in (("calibration", config["calibration_requests"]),
                                         ("heldout", config["heldout_requests"]))
                    for i in range(count)}
    require(set(plan_by_id) == expected_ids, "Incomplete or unexpected planned requests.")
    require(len(requests) == len(plans) and {r["request"] for r in requests} == expected_ids,
            "Missing or duplicate executed requests.")
    grouped_events = defaultdict(list)
    decision_by_arm = {(d["condition"], d["arm"]): d for d in decisions}
    require(len(decision_by_arm) == len(decisions) == len(calibrations) * 9,
            "Decision completeness mismatch.")
    for event in events:
        require(event["request"] in plan_by_id, "Unexpected event request.")
        grouped_events[event["request"]].append(event)
    valid_by_request = {}
    material_by_request = {}
    status_counts = Counter()
    for record in requests:
        request = record["request"]
        item = plan_by_id[request]
        n, phase, nonce = item["n"], item["phase"], item["nonce"]
        require(all(record[k] == item[k] for k in item if k != "faults"), "Request/plan mismatch.")
        require(nonce == f"{seed(config['seed'], request, 'nonce'):064x}", "Nonce mismatch.")
        material = {node: {} for node in range(1, n + 1)}
        secrets = {}
        if phase == "calibration":
            value = seed(config["seed"], request, "probe") % PRIME
            for node in material:
                material[node]["probe"] = {"x": node, "y": str(value)}
        else:
            for context in CONTEXTS:
                for method in METHODS:
                    arm = f"{context}:{method}"
                    t = decision_by_arm[(item["condition"], arm)]["threshold"]
                    if t is None:
                        continue
                    secret = seed(config["seed"], request, arm, "secret") % PRIME
                    secrets[arm] = str(secret)
                    rng = Random(seed(config["seed"], request, arm, "polynomial"))
                    coefficients = [secret] + [rng.randrange(PRIME) for _ in range(t - 1)]
                    for node in material:
                        value = sum(a * pow(node, power, PRIME)
                                    for power, a in enumerate(coefficients)) % PRIME
                        material[node][arm] = {"x": node, "y": str(value)}
        require(record["secrets"] == secrets, "Secret material mismatch.")
        material_by_request[request] = material
        node_events = grouped_events[request]
        require(len(node_events) == n and {e["node"] for e in node_events} == set(material),
                "Missing/duplicate node events.")
        valid = []
        for event in node_events:
            node = event["node"]
            require(event["phase"] == phase and event["condition"] == item["condition"],
                    "Event condition mismatch.")
            expected = {arm: commitment(request, nonce, arm, share)
                        for arm, share in material[node].items()}
            require(event["expected"] == expected, "Commitment mismatch with regenerated material.")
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
            require(event["fault"] == item["faults"][str(node)] == fault, "Fault schedule mismatch.")
            response = event["response"]
            valid_shape = (isinstance(response, dict) and response.get("ok") is True
                           and type(response.get("node")) is int and response["node"] == node
                           and response.get("request") == request and response.get("nonce") == nonce
                           and response.get("shares") == material[node])
            eligible = valid_shape and 0 <= event["elapsed_ms"] <= config["deadline_ms"]
            require(event["valid"] is eligible, "Recorded validity differs from replay.")
            require((event["status"] == "valid") == eligible, "Status/validity mismatch.")
            require(event["prepare_status"] == record["prepared"][node - 1],
                    "Prepare status mismatch.")
            if eligible:
                valid.append(event)
            status_counts[event["status"]] += 1
        valid_by_request[request] = sorted(valid, key=lambda e: e["elapsed_ms"])
    require(len(events) == sum(p["n"] for p in plans), "Unexpected node events.")
    for calibration in calibrations:
        condition = calibration["condition"]
        cal_items = [p for p in plans if p["condition"] == condition and p["phase"] == "calibration"]
        require(len(cal_items) == config["calibration_requests"], "Calibration sample count.")
        counts = [len(valid_by_request[p["request"]]) for p in cal_items]
        require(counts == calibration["counts"], "Calibration counts differ from raw events.")
        for context in CONTEXTS:
            n = cal_items[0]["n"]
            tmin = minimum(context, n)
            feasible = [t for t in range(tmin, n + 1)
                        if bound(sum(k >= t for k in counts), len(counts), n) >= pmin(context)]
            selected = max(feasible) if feasible else None
            rho = {"low": 0, "middle": .525, "high": 1}[context]
            thresholds = {"calibrated": selected, "fixed5_component": 5,
                          "tt_eq12_matched_policy": min(n, max(tmin, math.ceil(tmin + rho * (n - tmin))
                                                                + (context == "high")))}
            for method, t in thresholds.items():
                d = decision_by_arm[(condition, f"{context}:{method}")]
                require(d["threshold"] == t and d["minimum"] == tmin
                        and d["p_min"] == pmin(context), "Decision mismatch.")
                if method == "calibrated":
                    for e in d["calibration"]["evaluations"]:
                        s = sum(k >= e["threshold"] for k in counts)
                        require(e["successes"] == s and e["trials"] == len(counts)
                                and abs(e["lower"] - bound(s, len(counts), n)) < 1e-12,
                                "Calibration evaluation mismatch.")
    request_order = {r["request"]: i for i, r in enumerate(requests)}
    for calibration in calibrations:
        items = [p for p in plans if p["condition"] == calibration["condition"]]
        require(max(request_order[p["request"]] for p in items if p["phase"] == "calibration")
                < min(request_order[p["request"]] for p in items if p["phase"] == "heldout"),
                "Calibration/test order violated.")
    expected_outcomes = {(p["request"], f"{c}:{m}") for p in plans if p["phase"] == "heldout"
                         for c in CONTEXTS for m in METHODS}
    require(len(outcomes) == len(expected_outcomes)
            and {(r["request"], r["arm"]) for r in outcomes} == expected_outcomes,
            "Missing/duplicate arm outcomes.")
    grouped = {}
    for row in outcomes:
        item = plan_by_id[row["request"]]
        d = decision_by_arm[(item["condition"], row["arm"])]
        valid = valid_by_request[row["request"]]
        t = d["threshold"]
        require(row["threshold"] == t and row["responders"] == len(valid)
                and row["minimum"] == d["minimum"], "Outcome threshold/count mismatch.")
        require(row["rejected"] == (t is None), "Rejection mismatch.")
        require(row["policy_violation"] == (t is not None and t < d["minimum"]),
                "Policy flag mismatch.")
        if t is None:
            require(row["completed"] is None and row["finished_ms"] is None
                    and row["used_nodes"] == [], "Rejected arm has completion outcome.")
        elif len(valid) < t:
            require(row["completed"] is False and row["finished_ms"] is None
                    and row["used_nodes"] == [], "Completion with too few valid shares.")
        else:
            used = sorted(e["node"] for e in valid[:t])
            points = {node: int(material_by_request[row["request"]][node][row["arm"]]["y"])
                      for node in used}
            secret = seed(config["seed"], row["request"], row["arm"], "secret") % PRIME
            require(recover(points) == secret, "Independent interpolation failed.")
            require(row["used_nodes"] == used
                    and row["threshold_arrival_ms"] == valid[t - 1]["elapsed_ms"]
                    and row["finished_ms"] >= row["threshold_arrival_ms"]
                    and row["completed"] == (row["finished_ms"] <= config["deadline_ms"]),
                    "Reconstruction timing/count mismatch.")
        key = (row["condition"], row["context"], row["method"])
        group = grouped.setdefault(key, {k: row[k] for k in
            ("condition", "cycle", "n", "scenario", "context", "method",
             "threshold", "minimum", "policy_violation")})
        for metric in ("requests", "rejected", "completed"):
            group.setdefault(metric, 0)
        group["requests"] += 1
        group["rejected"] += row["rejected"]
        group["completed"] += row["completed"] is True
    for group in grouped.values():
        group["selected"] = group["requests"] - group["rejected"]
        group["completion_among_selected"] = (group["completed"] / group["selected"]
                                               if group["selected"] else None)
    require(summary["groups"] == list(grouped.values()), "Summary mismatch.")
    require(summary["status"] == "PASS" and summary["broadcast_requests"] == len(plans)
            and summary["arm_outcomes"] == len(outcomes)
            and summary["conditions"] == len(calibrations), "Summary totals mismatch.")
    starts = [e for e in lifecycle if e["event"] in ("start", "recovery")]
    cleanup = [e for e in lifecycle if e["event"] == "cleanup"]
    require(len(starts) == len({e["pid"] for e in starts}), "Repeated process PID.")
    require(set(e["pid"] for e in starts) == set(e["pid"] for e in cleanup)
            and all(not e["alive"] for e in cleanup), "Incomplete cleanup.")
    require(all(e["alive"] and e["pid"] != provenance["coordinator_pid"] for e in starts),
            "Custodian process not observed alive/distinct.")
    restart_count = 0
    for exited in (e for e in lifecycle if e["event"] == "injected_exit"):
        condition = exited["condition"]
        recovery = [e for e in starts if e["event"] == "recovery" and e["condition"] == condition]
        require(len(recovery) == 1 and recovery[0]["pid"] != exited["pid"]
                and not exited["alive"], "Invalid restart lifecycle.")
        test_items = [p for p in plans if p["condition"] == condition and p["phase"] == "heldout"]
        kill_index = config["heldout_requests"] // 3
        for p in test_items[kill_index:kill_index + 4]:
            event = next(e for e in grouped_events[p["request"]] if e["node"] == 1)
            require(not event["valid"] and event["pid"] == exited["pid"]
                    and event["status"] == "transport_error" and event["prepare_status"] != "ok",
                    "Missing actual down-process interval.")
        for p in test_items[kill_index + 4:]:
            event = next(e for e in grouped_events[p["request"]] if e["node"] == 1)
            require(event["pid"] == recovery[0]["pid"], "Recovery PID not used.")
        restart_count += 1
    expected_restarts = config["cycles"] * len(config["committees"]) if "process_restart" in config["scenarios"] else 0
    require(restart_count == expected_restarts, "Missing restart scenario.")
    return {"status": "PASS", "evidence_level": "local-preflight-only",
            "checks": "hashes, material, faults, response validity, calibration, decisions, interpolation, summary, restart, cleanup",
            "broadcast_requests": len(plans), "node_events": len(events),
            "arm_outcomes": len(outcomes), "processes": len(starts),
            "restarts": restart_count, "node_status_counts": dict(status_counts),
            "frozen_files_unchanged": len(frozen),
            "limit": "Artifact replay cannot independently remeasure historical wall-clock execution or establish multi-host validity."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    result = inspect(args.output_dir.resolve())
    path = args.output_dir / "verification.json"
    if path.exists():
        require(json.loads(path.read_text()) == result, "Existing verification differs.")
    else:
        path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
