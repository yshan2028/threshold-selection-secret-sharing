import sys,time,random,statistics as st,platform,json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import threshold_rule as tr
out=[]
for n,t in [(5,4),(9,8),(15,12),(15,15)]:
    a=[];b=[];c=[]
    F=[]
    for i in range(3000):
        rng=random.Random(i); sec=rng.randrange(1,tr.FIELD_PRIME)
        s=time.perf_counter(); sh=tr.share_secret(sec,n,t,rng); a.append(time.perf_counter()-s)
        keys=list(range(1,t+1)); s=time.perf_counter(); assert tr.reconstruct_secret({k:sh[k] for k in keys},t)==sec; b.append(time.perf_counter()-s)
    # decision: compare stored bounds with policy, n-1 candidates
    L={u:0.9 for u in range(2,n+1)}
    for i in range(20000):
        s=time.perf_counter(); f=[u for u in L if u>=t and L[u]>=.95]; d=max(f) if f else None; c.append(time.perf_counter()-s)
    out.append(dict(n=n,t=t,share_us=st.median(a)*1e6,rec_us=st.median(b)*1e6,decide_us=st.median(c)*1e6))
    print(out[-1])
s=time.perf_counter()
for i in range(200):
    tt=[tr.wilson_lower(k,1000,.05/14) for k in range(950,964)]
print('wilson 14 cand us',(time.perf_counter()-s)/200*1e6)
print(platform.python_version(),platform.machine(),platform.processor())
json.dump(out,open(sys.argv[1],'w'),indent=1)
