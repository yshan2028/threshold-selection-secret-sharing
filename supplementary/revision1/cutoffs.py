"""Is the split Wilson cut-off ever below the unsplit exact cut-off used in Proposition 1?"""
from common import *
bad=[];n_=0
for m in (128,250,500,1000,2000):
    for a in (.01,.05,.10):
        for p in (.75,.80,.83,.85,.90,.93,.95,.98):
            e=next((k for k in range(int(m*p),m+1) if binom.sf(k-1,m,p)<=a),m+1)
            for n in NS:
                w=next((k for k in range(int(m*p),m+1) if tr.wilson_lower(k,m,a/(n-1))>=p),m+1); n_+=1
                if w<e: bad.append((m,a,p,n,w,e))
print(n_,'settings; split Wilson below unsplit exact:',bad)
