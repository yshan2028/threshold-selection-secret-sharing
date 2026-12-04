"""Bounded threshold-component adapters; not a full TrustTrade implementation."""
import math

import threshold_rule as rule

LAMBDA = (.30, .20, .20, .15, .15)
BETA = (.05, .05, .05, .10)
OMEGA = (.45, .20, .20, .15)


def probability(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Probability must be a finite number in [0, 1].")
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise ValueError("Probability must be a finite number in [0, 1].")
    return float(value)


def domain(n, minimum):
    if type(n) is not int or type(minimum) is not int or not 2 <= minimum <= n:
        raise ValueError("Require integer 2 <= minimum <= n.")


def risk_score(vector, history, *, redistribute=False):
    """TrustTrade Eq. (8), using Table 5 defaults and declared normalized inputs."""
    if len(vector) != 5 or len(history) != 5:
        raise ValueError("Risk and history must contain five dimensions.")
    r = [probability(x) for x in vector]
    h = [probability(x) for x in history]
    if type(redistribute) is not bool:
        raise ValueError("redistribute must be boolean.")
    value = (sum(w * x for w, x in zip(LAMBDA, r))
             + BETA[0] * r[0] * r[2] + BETA[1] * r[1] * r[4]
             + BETA[2] * math.sqrt(sum((x - y) ** 2 for x, y in zip(r, h)))
             + BETA[3] * redistribute)
    return min(1.0, max(0.0, value))


def eq12(n, minimum, rho, *, high=False, redistribute=False, long=False):
    """Eq. (12) initializer/fallback, not Eq. (9)'s optimizer."""
    domain(n, minimum)
    rho = probability(rho)
    if any(type(flag) is not bool for flag in (high, redistribute, long)):
        raise ValueError("Policy flags must be boolean.")
    initial = math.ceil(minimum + rho * (n - minimum))
    return min(n, max(minimum, initial + high + redistribute + long))


def objective(n, minimum, rho, *, latency, penalty, high=False,
              p=.20, alpha=.92):
    """Enumerate Eqs. (9)-(11) only when explicit deployment costs are provided.

    The local preflight never calls this adapter. The small epsilon (1e-12)
    and lowest-threshold tie break are declared implementation choices.
    """
    domain(n, minimum)
    rho, p, alpha = map(probability, (rho, p, alpha))
    if type(high) is not bool:
        raise ValueError("high must be boolean.")
    if latency is None or penalty is None:
        raise ValueError("Explicit latency and policy-penalty cost maps are required.")
    lower = max(minimum, math.ceil(minimum + rho * (n - minimum)),
                math.ceil(2 * n / 3) if high else minimum)
    candidates = list(range(lower, n + 1))
    normalized = []
    for costs in (latency, penalty):
        if not isinstance(costs, dict) or any(t not in costs for t in candidates):
            raise ValueError("Cost maps must cover every feasible threshold.")
        values = [costs[t] for t in candidates]
        if any(isinstance(x, bool) or not isinstance(x, (int, float))
               or not math.isfinite(x) or x < 0 for x in values):
            raise ValueError("Costs must be finite nonnegative numbers.")
        lo, hi = min(values), max(values)
        normalized.append({t: (costs[t] - lo) / (hi - lo + 1e-12)
                           for t in candidates})
    values = {}
    for t in candidates:
        collude = sum(math.comb(n, z) * p**z * (1 - p)**(n - z)
                      for z in range(t, n + 1))
        fail = sum(math.comb(n, z) * alpha**z * (1 - alpha)**(n - z)
                   for z in range(t))
        values[t] = (OMEGA[0] * collude + OMEGA[1] * normalized[0][t]
                     + OMEGA[2] * normalized[1][t] + OMEGA[3] * fail)
    return min(candidates, key=lambda t: (values[t], t)), values


def calibrated(context, n, counts):
    """Existing selector without inventing a response-probability stratum."""
    if context not in rule.CONTEXT_POLICY:
        raise ValueError("Unknown context.")
    if type(n) is not int or n < 2:
        raise ValueError("Committee size must be an integer >= 2.")
    minimum = rule.threshold_minimum(context, n)
    domain(n, minimum)
    if not counts or any(type(k) is not int or not 0 <= k <= n for k in counts):
        raise ValueError("Complete calibration counts in [0, n] are required.")
    p_min = rule.CONTEXT_POLICY[context]["p_min"]
    evaluations = []
    for t in range(2, n + 1):
        successes = sum(k >= t for k in counts)
        lower = rule.wilson_lower(successes, len(counts), rule.FAMILY_ALPHA / (n - 1))
        evaluations.append({"threshold": t, "successes": successes,
                            "trials": len(counts), "lower": lower,
                            "accepted": t >= minimum and lower >= p_min})
    feasible = [e["threshold"] for e in evaluations if e["accepted"]]
    return {"threshold": max(feasible) if feasible else None,
            "minimum": minimum, "p_min": p_min, "evaluations": evaluations}
