#!/usr/bin/env python3
"""The recommended setting of the rule (Algorithm 1 and Fig. 1 of the paper).

For one request group c, committee size n and response stratum, the rule
returns the largest threshold t with t_min(c) <= t <= n - 1 whose completion
count in the calibration log passes one unsplit exact binomial test at level
alpha (Proposition 1). If no threshold passes, it refuses the request.

The base setting used for the main tables is ``threshold_rule.decision_for_context``
(split Wilson bound, candidates up to n). Standard library only.
"""

from __future__ import annotations

import operating_characteristics as oc
import threshold_rule as tr


def critical_count(m: int, p_min: float, alpha: float = tr.FAMILY_ALPHA) -> int:
    """Smallest k with Pr(Binomial(m, p_min) >= k) <= alpha (m + 1 if none).

    A completion count of at least k means that the one-sided Clopper-Pearson
    lower bound at level alpha reaches p_min.
    """
    for k in range(int(m * p_min), m + 1):
        if oc.binom_tail(m, p_min, k) <= alpha:
            return k
    return m + 1


def select_threshold(
    context: str,
    n: int,
    calibration_counts: list[int],
    alpha: float = tr.FAMILY_ALPHA,
) -> dict[str, object]:
    """Algorithm 1: largest t in [t_min, n - 1] that passes the exact test, else refuse.

    ``calibration_counts`` holds, for each logged request, the number of
    custodians that returned a valid share by the deadline.
    """
    p_min = float(tr.CONTEXT_POLICY[context]["p_min"])
    t_min = oc.t_min_int(context, n)
    m = len(calibration_counts)
    k_crit = critical_count(m, p_min, alpha)
    passed = [
        t for t in range(t_min, n)  # cap: t <= n - 1
        if sum(count >= t for count in calibration_counts) >= k_crit
    ]
    if passed:
        return {"decision": "select", "threshold": max(passed), "critical_count": k_crit}
    reason = "no candidate below n" if t_min > n - 1 else "exact test not passed"
    return {"decision": "refuse", "threshold": None, "critical_count": k_crit, "reason": reason}
