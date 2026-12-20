"""TrustTrade's Eq. (10) on the 45-cell grid: cells whose lower limit already misses p_min,
so that no weight vector or service constraint on Eq. (11) can yield a compliant threshold."""
import math
from itertools import product

from common import G, NS, PMIN, QS, completion, oc, rate
from exact_analyses import MAPS
import local_nodes_comparators as tt

for name, risk_inputs in MAPS.items():
    misses, tmin_misses = set(), set()
    for n, q in product(NS, QS):
        P = completion(n, rate(q))
        for g, x in zip(G, risk_inputs):
            tmin = oc.t_min_int(g, n)
            score = tt.risk_score([x] * 5, [x] * 5)
            lower = max(tmin, math.ceil(round(tmin + score * (n - tmin), 9)),
                        math.ceil(2 * n / 3) if g == "high" else 2)
            if P[lower] < PMIN[g]:
                misses.add((n, q, g))
            if P[tmin] < PMIN[g]:
                tmin_misses.add((n, q, g))
    print(name, "lowest allowed threshold misses:", len(misses),
          "of which t_min itself misses:", len(misses & tmin_misses))
