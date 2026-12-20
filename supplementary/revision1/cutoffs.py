"""Is the split Wilson cut-off ever below the unsplit exact cut-off used in Proposition 1?"""
from common import NS, binom, tr


def first_passing(m, p0, passes):
    """Smallest count k that passes, or m + 1 if none does."""
    return next((k for k in range(int(m * p0), m + 1) if passes(k)), m + 1)


settings = 0
below = []
for m in (128, 250, 500, 1000, 2000):
    for alpha in (0.01, 0.05, 0.10):
        for p0 in (0.75, 0.80, 0.83, 0.85, 0.90, 0.93, 0.95, 0.98):
            exact = first_passing(m, p0, lambda k: binom.sf(k - 1, m, p0) <= alpha)
            for n in NS:
                wilson = first_passing(m, p0, lambda k: tr.wilson_lower(k, m, alpha / (n - 1)) >= p0)
                settings += 1
                if wilson < exact:
                    below.append((m, alpha, p0, n, wilson, exact))
print(settings, "settings; split Wilson below unsplit exact:", below)
