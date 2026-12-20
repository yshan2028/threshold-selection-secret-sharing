"""Shared pieces of the revision analyses. Settings are fixed in PLAN.md."""
import math
import sys
from pathlib import Path

import numpy as np
from scipy.stats import beta as beta_dist, binom
from scipy.special import betaln, betaincc

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(HERE.parent))
import operating_characteristics as oc  # noqa: E402
import threshold_rule as tr  # noqa: E402

NS, QS, G = (5, 7, 9, 11, 15), (60, 80, 95), ("low", "middle", "high")
PMIN = {"low": 0.80, "middle": 0.90, "high": 0.95}
# purchase records per value group; weights for pooled calibration and coverage
RECORDS = {"low": 98851, "middle": 96649, "high": 92781}
ALPHA = 0.05


def e_value(k, m, p0):
    """Uniform mixture over (p0, 1] of the likelihood ratio against p0."""
    a, b = k + 1, m - k + 1
    log_num = betaln(a, b) + math.log(max(betaincc(a, b, p0), 1e-300)) - math.log(1 - p0)
    return math.exp(min(700, log_num - k * math.log(p0) - (m - k) * math.log(1 - p0)))


def critical(rule, m, p0, candidates):
    """Smallest number of completions that passes the rule (m + 1: none does)."""
    name, split = rule
    a = ALPHA / candidates if split else ALPHA
    for k in range(int(m * p0), m + 1):
        if name == "wilson":
            ok = tr.wilson_lower(k, m, a) >= p0
        elif name == "exact":
            ok = binom.sf(k - 1, m, p0) <= a
        elif name == "evalue":
            ok = e_value(k, m, p0) >= 1 / a
        if ok:
            return k
    return m + 1


RULES = {
    "point": None,
    "wilson_split": ("wilson", True), "exact_split": ("exact", True),
    "wilson_unsplit": ("wilson", False), "exact_unsplit": ("exact", False),
    "evalue_split": ("evalue", True), "evalue_unsplit": ("evalue", False),
}


def kcrit(rule, n, p0, m):
    if rule == "point":
        return math.ceil(round(p0 * m, 9))
    return critical(RULES[rule], m, p0, n - 1)


def completion(n, r):
    return {t: float(binom.sf(t - 1, n, r)) for t in range(2, n + 1)}


def rate(q_pct):
    return 1 - (1 - q_pct / 100) ** 3
