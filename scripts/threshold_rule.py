"""Shared code: workload, response simulation, Shamir check and decision rule.

Standard library only. The analysis scripts in this folder import it.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from random import Random
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "amazon-purchases.csv"
MANIFEST_PATH = ROOT / "data" / "manifest.json"

BASE_SEED = 20260928
POLICY_VERSION = "policy-v1"
DATE_START = "2020-09-28"
DATE_END = "2022-10-31"
COMMITTEE_SIZES = (5, 7, 9, 11, 15)
RESPONSE_PROBABILITIES = (0.60, 0.80, 0.95)
RESPONSE_SLOTS = 3
RESPONSE_SLOT_POLICIES = ("union_once", "first_slot_only", "any_single_slot")
BOOTSTRAP_UNITS = ("context_level", "run_block_within_context")
CALIBRATION_RUNS = 1000
HELDOUT_RUNS = 30
BOOTSTRAP_RESAMPLES = 2000
FAMILY_ALPHA = 0.05
CALIBRATION_FRACTION = 0.70
FIXED_THRESHOLD = 5
FIELD_PRIME = 2**127 - 1

CONTEXT_ORDER = ("low", "middle", "high")
CONTEXT_POLICY = {
    "low": {"threshold_rule": "2", "p_min": 0.80},
    "middle": {"threshold_rule": "ceil(0.6*n)", "p_min": 0.90},
    "high": {"threshold_rule": "ceil(0.8*n)", "p_min": 0.95},
}

# Fixed thresholds compared with the rule: t = 5, ceil(0.6n), ceil(0.8n).
FIXED_BASELINES = ("t5", "t_ceil06n", "t_ceil08n")

Z95 = NormalDist().inv_cdf(0.975)


@dataclass
class Workload:
    calibration_values: list[float]
    heldout_values: list[float]
    calibration_response_ids: int
    heldout_response_ids: int
    context_counts: dict[str, int]
    tertiles: dict[str, float]
    stats: dict[str, int]


# --- files ------------------------------------------------------------------


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repo_relative(path: Path) -> str:
    """Return ``path`` relative to the repository root when it lies inside it."""
    path = Path(path).resolve()
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def write_json(path: Path, value: object) -> None:
    path.write_text(
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    if not rows:
        raise ValueError(f"Cannot write an empty CSV: {path}")
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


# --- seeds ------------------------------------------------------------------


def stable_material_id(n: int, q_pct: int, run: int, context_index: int) -> str:
    raw = f"material|{n}|{q_pct}|{run}|{context_index}".encode("ascii")
    return hashlib.sha256(raw).hexdigest()[:20]


def calibration_seed(n: int, q_pct: int, base_seed: int = BASE_SEED) -> int:
    return base_seed + 1_000_000 + n * 10_000 + q_pct


def heldout_seed(
    n: int, q_pct: int, run: int, context_index: int, base_seed: int = BASE_SEED
) -> int:
    return base_seed + 2_000_000 + n * 10_000 + q_pct * 100 + run * 10 + context_index


def bootstrap_seed(n: int, q_pct: int, base_seed: int = BASE_SEED) -> int:
    return base_seed + 3_000_000 + n * 10_000 + q_pct


# --- workload ---------------------------------------------------------------


def iter_rows(path: Path) -> Iterator[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def is_in_slice(order_date: str) -> bool:
    return DATE_START <= order_date <= DATE_END


def parse_value(row: dict[str, str]) -> tuple[float | None, str | None]:
    """Return price x quantity, or None and the reason the row is excluded."""
    raw_price = (row.get("Purchase Price Per Unit") or "").strip()
    raw_quantity = (row.get("Quantity") or "").strip()
    if not raw_price:
        return None, "missing_price"
    if not raw_quantity:
        return None, "missing_quantity"
    try:
        price = float(raw_price)
        quantity = float(raw_quantity)
    except ValueError:
        return None, "unparseable_value"
    if not math.isfinite(price) or not math.isfinite(quantity):
        return None, "nonfinite_value"
    if price < 0 or quantity < 0:
        return None, "negative_value"
    return price * quantity, None


def collect_slice_response_ids(path: Path) -> tuple[set[str], dict[str, int]]:
    response_ids: set[str] = set()
    stats: Counter[str] = Counter()
    for row in iter_rows(path):
        if not is_in_slice((row.get("Order Date") or "").strip()):
            continue
        stats["slice_rows"] += 1
        response_id = (row.get("Survey ResponseID") or "").strip()
        if response_id:
            response_ids.add(response_id)
        else:
            stats["missing_response_id"] += 1
    return response_ids, dict(stats)


def split_response_ids(response_ids: set[str]) -> tuple[set[str], set[str]]:
    """Split respondents 70/30 into calibration and held-out sets (sorted IDs)."""
    ordered = sorted(response_ids)
    calibration_count = math.floor(len(ordered) * CALIBRATION_FRACTION)
    if calibration_count <= 0 or calibration_count >= len(ordered):
        raise ValueError("The respondent split does not give two non-empty sets.")
    return set(ordered[:calibration_count]), set(ordered[calibration_count:])


def tertile(values: list[float], fraction: float) -> float:
    return percentile(values, fraction)


def context_for_value(value: float, tertiles: dict[str, float]) -> str:
    if value <= tertiles["low_upper"]:
        return "low"
    if value <= tertiles["middle_upper"]:
        return "middle"
    return "high"


def load_workload(path: Path, expected_records: int | None) -> Workload:
    """Read the date slice, split respondents and count held-out contexts."""
    response_ids, id_stats = collect_slice_response_ids(path)
    if id_stats.get("missing_response_id", 0):
        raise ValueError("The date slice contains blank Survey ResponseID values.")
    calibration_ids, heldout_ids = split_response_ids(response_ids)

    calibration_values: list[float] = []
    heldout_values: list[float] = []
    stats: Counter[str] = Counter(id_stats)
    stats["calibration_response_ids"] = len(calibration_ids)
    stats["heldout_response_ids"] = len(heldout_ids)

    for row in iter_rows(path):
        if not is_in_slice((row.get("Order Date") or "").strip()):
            continue
        response_id = (row.get("Survey ResponseID") or "").strip()
        if response_id in calibration_ids:
            partition = "calibration"
        elif response_id in heldout_ids:
            partition = "heldout"
        else:
            stats["unassigned_response_id"] += 1
            continue
        stats[f"{partition}_rows"] += 1
        value, exclusion = parse_value(row)
        if exclusion:
            stats[f"{partition}_excluded_{exclusion}"] += 1
            continue
        stats[f"{partition}_eligible_rows"] += 1
        for field, label in (
            ("Category", "category"),
            ("Shipping Address State", "shipping_state"),
        ):
            if not (row.get(field) or "").strip():
                stats[f"{partition}_missing_{label}"] += 1
        if partition == "calibration":
            calibration_values.append(value)
        else:
            heldout_values.append(value)

    if expected_records is not None and stats["slice_rows"] != expected_records:
        raise ValueError(
            f"Slice row count {stats['slice_rows']} does not match the "
            f"manifest value {expected_records}."
        )
    if stats["unassigned_response_id"]:
        raise ValueError("A row in the slice could not be assigned to a partition.")
    if not calibration_values or not heldout_values:
        raise ValueError("Both partitions must contain eligible values.")

    tertiles = {
        "low_upper": tertile(calibration_values, 1 / 3),
        "middle_upper": tertile(calibration_values, 2 / 3),
    }
    context_counts = dict.fromkeys(CONTEXT_ORDER, 0)
    for value in heldout_values:
        context_counts[context_for_value(value, tertiles)] += 1
    for context in CONTEXT_ORDER:
        stats[f"heldout_context_{context}"] = context_counts[context]

    return Workload(
        calibration_values=calibration_values,
        heldout_values=heldout_values,
        calibration_response_ids=len(calibration_ids),
        heldout_response_ids=len(heldout_ids),
        context_counts=context_counts,
        tertiles=tertiles,
        stats=dict(stats),
    )


def load_checked_workload(
    data_path: Path, manifest_path: Path
) -> tuple[Workload, dict]:
    """Check the data file against the manifest SHA-256, then load it."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected_sha = manifest["local_file"]["sha256"]
    actual_sha = sha256_file(data_path)
    if actual_sha != expected_sha:
        raise ValueError(
            f"Data SHA-256 mismatch: expected {expected_sha}, got {actual_sha}"
        )
    workload = load_workload(data_path, int(manifest["study_slice"]["records"]))
    return workload, manifest


# --- response schedule and reconstruction ----------------------------------


def simulate_response_schedule(
    rng: Random,
    n: int,
    q: float,
    policy: str = "union_once",
    slots: int = RESPONSE_SLOTS,
) -> tuple[list[int], list[int]]:
    """Return the responding custodians and the new responders in each slot.

    ``union_once`` counts a custodian once if it responds in any slot; the
    other two policies are kept for sensitivity reruns.
    """
    if policy not in RESPONSE_SLOT_POLICIES:
        raise ValueError(f"Unknown response-slot policy: {policy}")
    responded = [False] * n
    slot_new_counts: list[int] = []
    slot_responders: list[list[int]] = []
    for _ in range(slots):
        new_count = 0
        current: list[int] = []
        for index in range(n):
            available = rng.random() < q
            if available:
                current.append(index + 1)
            if not responded[index] and available:
                responded[index] = True
                new_count += 1
        slot_new_counts.append(new_count)
        slot_responders.append(current)
    if policy == "union_once":
        selected = [index + 1 for index, value in enumerate(responded) if value]
    elif policy == "first_slot_only":
        selected = slot_responders[0]
    else:
        selected = max(slot_responders, key=lambda values: (len(values), values))
    return selected, slot_new_counts


def calibration_counts(
    n: int,
    q: float,
    base_seed: int,
    runs: int = CALIBRATION_RUNS,
    policy: str = "union_once",
    slots: int = RESPONSE_SLOTS,
) -> list[int]:
    """Number of responding custodians in each calibration run."""
    rng = Random(calibration_seed(n, int(round(q * 100)), base_seed))
    return [
        len(simulate_response_schedule(rng, n, q, policy, slots)[0])
        for _ in range(runs)
    ]


def share_secret(secret: int, n: int, threshold: int, rng: Random) -> dict[int, int]:
    """Standard Shamir sharing over GF(FIELD_PRIME)."""
    if not 1 <= threshold <= n:
        raise ValueError("The sharing threshold must satisfy 1 <= threshold <= n.")
    coefficients = [secret % FIELD_PRIME]
    coefficients.extend(rng.randrange(0, FIELD_PRIME) for _ in range(threshold - 1))
    shares: dict[int, int] = {}
    for x in range(1, n + 1):
        value = 0
        for coefficient in reversed(coefficients):
            value = (value * x + coefficient) % FIELD_PRIME
        shares[x] = value
    return shares


def reconstruct_secret(shares: dict[int, int], threshold: int) -> int:
    """Recover the constant term by Lagrange interpolation at zero."""
    if len(shares) < threshold:
        raise ValueError("Insufficient shares for reconstruction.")
    selected = sorted(shares.items())[:threshold]
    secret = 0
    for x_i, y_i in selected:
        numerator = 1
        denominator = 1
        for x_j, _ in selected:
            if x_i == x_j:
                continue
            numerator = (numerator * (-x_j)) % FIELD_PRIME
            denominator = (denominator * (x_i - x_j)) % FIELD_PRIME
        lagrange = numerator * pow(denominator, -1, FIELD_PRIME)
        secret = (secret + y_i * lagrange) % FIELD_PRIME
    return secret


def matched_reconstruction(
    n: int, threshold: int, responders: list[int], material_seed: int
) -> bool:
    """Share a secret at ``threshold`` and try to rebuild it from the responders."""
    secret = material_seed % FIELD_PRIME
    shares = share_secret(secret, n, threshold, Random(material_seed + threshold))
    if len(responders) < threshold:
        return False
    available_shares = {index: shares[index] for index in responders}
    return reconstruct_secret(available_shares, threshold) == secret


def fixed_threshold(name: str, n: int) -> int:
    if name == "t5":
        return FIXED_THRESHOLD
    if name == "t_ceil06n":
        return math.ceil(0.6 * n)
    if name == "t_ceil08n":
        return math.ceil(0.8 * n)
    raise ValueError(f"Unknown fixed threshold: {name}")


# --- statistics -------------------------------------------------------------


def wilson_lower(successes: int, trials: int, alpha: float) -> float:
    """One-sided Wilson lower bound at level 1 - alpha."""
    if trials <= 0:
        raise ValueError("The Wilson bound needs at least one trial.")
    point = successes / trials
    z = NormalDist().inv_cdf(1 - alpha)
    z2 = z * z
    denominator = 1 + z2 / trials
    centre = point + z2 / (2 * trials)
    spread = z * math.sqrt(point * (1 - point) / trials + z2 / (4 * trials * trials))
    lower = (centre - spread) / denominator
    return min(1.0, max(0.0, lower))


def wilson_interval(s: int, n: int, z: float = Z95) -> tuple[float, float]:
    """Two-sided Wilson score interval (95% by default)."""
    p = s / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def newcombe_paired(a: int, b: int, c: int, d: int) -> tuple[float, float]:
    """95% interval for p1 - p2 from a paired 2x2 table (Newcombe 1998, method 10).

    a: both succeed, b: rule only, c: fixed threshold only, d: both fail.
    """
    n = a + b + c + d
    p1, p2 = (a + b) / n, (a + c) / n
    l1, u1 = wilson_interval(a + b, n)
    l2, u2 = wilson_interval(a + c, n)
    cross = a * d - b * c
    if cross > n / 2:
        cross_star = cross - n / 2
    elif cross >= 0:
        cross_star = 0.0
    else:
        cross_star = cross
    den = (a + b) * (c + d) * (a + c) * (b + d)
    phi = cross_star / math.sqrt(den) if den > 0 else 0.0
    diff = p1 - p2
    dl = math.sqrt(
        max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2)
    )
    du = math.sqrt(
        max(0.0, (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2)
    )
    return diff - dl, diff + du


def exact_completion(n: int, t: int, q: float, slots: int = RESPONSE_SLOTS) -> float:
    """P(at least t of n custodians respond), r = 1 - (1 - q)^slots per custodian."""
    r = 1 - (1 - q) ** slots
    return sum(math.comb(n, k) * r**k * (1 - r) ** (n - k) for k in range(t, n + 1))


def percentile(values: list[float], fraction: float) -> float:
    """Linear-interpolation percentile (same as numpy's default method)."""
    if not values:
        raise ValueError("Cannot compute a percentile of an empty sequence.")
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


# --- decision rule ----------------------------------------------------------


def threshold_minimum(
    context: str, n: int, context_policy: dict = CONTEXT_POLICY
) -> int:
    rule = context_policy[context]["threshold_rule"]
    if rule == "2":
        return 2
    if rule == "ceil(0.6*n)":
        return math.ceil(0.6 * n)
    if rule == "ceil(0.8*n)":
        return math.ceil(0.8 * n)
    raise ValueError(f"Unknown threshold rule: {rule}")


def _rejection(context, n, q, policy_version, minimum, p_min, reason):
    return {
        "context": context,
        "n": n,
        "q": q,
        "policy_version": policy_version,
        "minimum_threshold": minimum,
        "p_min": p_min,
        "selected_threshold": None,
        "decision": "reject",
        "rejection_reason": reason,
        "candidate_evaluations": [],
    }


def decision_for_context(
    context: str,
    n: int,
    response_stratum: float,
    calibration_counts: list[int],
    policy_version: str = POLICY_VERSION,
    family_alpha: float = FAMILY_ALPHA,
    context_policy: dict = CONTEXT_POLICY,
) -> dict[str, object]:
    """Select the largest t >= t_min whose Wilson lower bound reaches p_min.

    Candidates are t = 2..n with a Bonferroni split of ``family_alpha``. If no
    candidate qualifies, the rule returns an explicit rejection.
    """
    q = response_stratum
    if policy_version != POLICY_VERSION:
        return _rejection(
            context, n, q, policy_version, None, None, "invalid_policy_version"
        )
    if context not in context_policy:
        raise ValueError(f"Unknown context group: {context}")
    p_min = float(context_policy[context]["p_min"])
    if not isinstance(n, int) or n < 2:
        return _rejection(
            context, n, q, policy_version, None, p_min, "invalid_candidate_domain"
        )
    if not calibration_counts or any(
        not isinstance(count, int) or count < 0 or count > n
        for count in calibration_counts
    ):
        return _rejection(
            context,
            n,
            q,
            policy_version,
            threshold_minimum(context, n, context_policy),
            p_min,
            "incomplete_calibration_record",
        )

    candidates = list(range(2, n + 1))
    alpha_candidate = family_alpha / len(candidates)
    minimum = threshold_minimum(context, n, context_policy)
    trials = len(calibration_counts)
    evaluations: list[dict[str, object]] = []
    feasible: list[int] = []
    for threshold in candidates:
        successes = sum(count >= threshold for count in calibration_counts)
        lower = wilson_lower(successes, trials, alpha_candidate)
        accepted = threshold >= minimum and lower >= p_min
        evaluations.append(
            {
                "threshold": threshold,
                "successes": successes,
                "trials": trials,
                "point_estimate": successes / trials,
                "wilson_lower": lower,
                "accepted": accepted,
            }
        )
        if accepted:
            feasible.append(threshold)

    if feasible:
        selected: int | None = max(feasible)
        rejection_reason = None
    else:
        selected = None
        if any(item["threshold"] >= minimum for item in evaluations):
            rejection_reason = "wilson_lower_bound_below_policy_requirement"
        else:
            rejection_reason = "all_candidates_below_declared_minimum"

    return {
        "context": context,
        "n": n,
        "q": q,
        "policy_version": policy_version,
        "minimum_threshold": minimum,
        "p_min": p_min,
        "selected_threshold": selected,
        "decision": "select" if selected is not None else "reject",
        "rejection_reason": rejection_reason,
        "candidate_evaluations": evaluations,
    }


def calibrate_all(
    base_seed: int, runs: int = CALIBRATION_RUNS, policy: str = "union_once"
) -> dict[tuple[int, int], dict[str, dict[str, object]]]:
    """Decisions for every (n, q) and context group."""
    decisions = {}
    for n in COMMITTEE_SIZES:
        for q in RESPONSE_PROBABILITIES:
            counts = calibration_counts(n, q, base_seed, runs, policy)
            decisions[(n, int(round(q * 100)))] = {
                context: decision_for_context(context, n, q, counts)
                for context in CONTEXT_ORDER
            }
    return decisions


def bootstrap_delta(
    rows_by_context: dict[str, list[dict[str, object]]],
    contexts: list[str],
    n: int,
    q_pct: int,
    resamples: int,
    unit: str = "run_block_within_context",
    base_seed: int = BASE_SEED,
) -> tuple[float | None, float | None]:
    """95% percentile bootstrap of rule minus t = 5 completion (percentage points)."""
    if not contexts:
        return None, None
    if unit not in BOOTSTRAP_UNITS:
        raise ValueError(f"Unknown bootstrap unit: {unit}")
    context_means: dict[str, tuple[float, float]] = {}
    for context in contexts:
        rows = rows_by_context[context]
        conditioned = sum(float(row["conditioned_success"]) for row in rows) / len(rows)
        fixed = sum(float(row["fixed_success"]) for row in rows) / len(rows)
        context_means[context] = (conditioned, fixed)

    rng = Random(bootstrap_seed(n, q_pct, base_seed))
    deltas: list[float] = []
    for _ in range(resamples):
        if unit == "context_level":
            sampled = [contexts[rng.randrange(len(contexts))] for _ in contexts]
            conditioned = sum(context_means[c][0] for c in sampled) / len(sampled)
            fixed = sum(context_means[c][1] for c in sampled) / len(sampled)
        else:
            conditioned_values: list[float] = []
            fixed_values: list[float] = []
            for context in contexts:
                rows = rows_by_context[context]
                sampled_rows = [rows[rng.randrange(len(rows))] for _ in rows]
                conditioned_values.append(
                    sum(float(row["conditioned_success"]) for row in sampled_rows)
                    / len(sampled_rows)
                )
                fixed_values.append(
                    sum(float(row["fixed_success"]) for row in sampled_rows)
                    / len(sampled_rows)
                )
            conditioned = sum(conditioned_values) / len(conditioned_values)
            fixed = sum(fixed_values) / len(fixed_values)
        deltas.append((conditioned - fixed) * 100)
    return percentile(deltas, 0.025), percentile(deltas, 0.975)
