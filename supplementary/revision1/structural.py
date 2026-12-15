"""TrustTrade's Eq. (10) on the 45-cell grid: cells whose lower limit already misses p_min,
so that no weight vector or service constraint on Eq. (11) can yield a compliant threshold."""
from itertools import product
from common import *
from exact_analyses import MAPS, optimizer, completion
import local_nodes_comparators as tt
for name, mp in MAPS.items():
    miss, refuse = [], []
    for n, q in product(NS, QS):
        P = completion(n, rate(q))
        for g, x in zip(G, mp):
            tm = oc.t_min_int(g, n)
            rho = tt.risk_score([x] * 5, [x] * 5)
            lo = max(tm, math.ceil(round(tm + rho * (n - tm), 9)), math.ceil(2 * n / 3) if g == "high" else 2)
            if P[lo] < PMIN[g]: miss.append((n, q, g))
            if P[tm] < PMIN[g]: refuse.append((n, q, g))
    print(name, "lowest allowed threshold misses:", len(miss), "of which t_min itself misses:", len(set(miss) & set(refuse)))
