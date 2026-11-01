#!/usr/bin/env python3
"""Check the selected thresholds against the exact completion probability (Table 3).

Under the response model (three slots, response probability q per slot, one
share per custodian) a custodian delivers by the deadline with probability
r = 1 - (1 - q)^3, so the number of shares is Binomial(n, r). The selected
thresholds are those of Table 2 (primary seed). Standard library only.
"""

from math import ceil, comb, sqrt
from statistics import NormalDist

# fmt: off
SELECTED = {
    (5, 60): [4, 4, None], (5, 80): [5, 5, 4], (5, 95): [5, 5, 5],
    (7, 60): [6, 6, None], (7, 80): [7, 7, 6], (7, 95): [7, 7, 7],
    (9, 60): [8, 7, None], (9, 80): [9, 9, 8], (9, 95): [9, 9, 9],
    (11, 60): [10, 9, 9], (11, 80): [11, 10, 10], (11, 95): [11, 11, 11],
    (15, 60): [13, 13, 12], (15, 80): [15, 14, 14], (15, 95): [15, 15, 15],
}
# fmt: on
P_MIN = [0.80, 0.90, 0.95]
GROUPS = ["low", "middle", "high"]
CALIBRATION_RUNS = 1000


def exact(n, q, t):
    """P(at least t of n shares by the deadline); q in percent."""
    r = 1 - (1 - q / 100) ** 3
    return sum(comb(n, k) * r**k * (1 - r) ** (n - k) for k in range(t, n + 1))


def t_min(n):
    return [2, ceil(0.6 * n - 1e-9), ceil(0.8 * n - 1e-9)]


def wilson(p, m, z):
    return (p + z * z / (2 * m) - z * sqrt(p * (1 - p) / m + z * z / (4 * m * m))) / (
        1 + z * z / m
    )


def report():
    """Return the lines of the check, one per context cell plus a summary."""
    lines = []
    for (n, q), sel in SELECTED.items():
        z = NormalDist().inv_cdf(1 - 0.05 / (n - 1))
        for g in range(3):
            cand = range(t_min(n)[g], n + 1)
            best = max([t for t in cand if exact(n, q, t) >= P_MIN[g]], default=None)
            expected = max(
                [
                    t
                    for t in cand
                    if wilson(exact(n, q, t), CALIBRATION_RUNS, z) >= P_MIN[g]
                ],
                default=None,
            )
            s = sel[g]
            # fmt: off
            fields = [
                n, q, GROUPS[g], "selected", s,
                "exact", None if s is None else round(exact(n, q, s), 4),
                "best admissible", best, "rule with exact p", expected,
            ]
            # fmt: on
            lines.append(" ".join(str(f) for f in fields))

    for name, rule in [
        ("t=5", lambda n: 5),
        ("ceil(0.6n)", lambda n: t_min(n)[1]),
        ("ceil(0.8n)", lambda n: t_min(n)[2]),
    ]:
        both = miss_t = miss_p = 0
        for n, q in SELECTED:
            t = rule(n)
            for g in range(3):
                if t < t_min(n)[g]:
                    miss_t += 1
                elif exact(n, q, t) < P_MIN[g]:
                    miss_p += 1
                else:
                    both += 1
        lines.append(
            f"{name} met both {both} missed t_min {miss_t} missed p_min {miss_p}"
        )
    return lines


def main():
    print("\n".join(report()))


if __name__ == "__main__":
    main()
