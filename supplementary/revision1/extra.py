"""Ranges quoted in the revision text, from the stored results; no new design choices."""
import csv, json, statistics
from collections import Counter
from common import *
E=json.load(open(HERE/'exact_results.json')); R=json.load(open(HERE/'replay_results.json'))['results']
g=E['G']['grid']
for mp in ('0/0.5/1','0/0.25/0.5','0/0/0'):
    x=[i for i in g if i['map']==mp]; print(mp,'miss',min(i['miss'] for i in x),max(i['miss'] for i in x),Counter(i['miss'] for i in x),'full',min(i['full'] for i in x),max(i['full'] for i in x),'single',x[0]['single'])
hw=lambda c:100*(c[1]-c[0])/2 if c else 0
print('max half width offered',max((hw(x['offered_ci']),k) for k,x in R.items()),'accepted',max((hw(x['accepted_ci']),k) for k,x in R.items()),'paired',max((hw(x.get('paired_ci')),k) for k,x in R.items()))
for k,x in R.items():
    if 'w4' in k and ('omission|low' in k or 'process_restart|low' in k or '0.1|low' in k or 'omission|middle' in k): print(k,round(x['offered'],3),x['mean_t'])
# unsplit exact on every stored seed
ch=[]
folders={p.name:p for p in (REPO/'results/heldout').glob('seed*')}; folders.update({p.name:p for p in (REPO/'results_seeds').glob('seed*') if p.is_dir()})
tot=Counter()
for name,p in sorted(folders.items()):
    seed=int(name[4:]); d={(int(r['n']),int(r['q_pct']),r['context']):(int(r['selected_threshold']) if r['selected_threshold'] else None) for r in csv.DictReader(open(p/'decisions.csv'))}
    for n in NS:
        for q in QS:
            log=tr.calibration_counts(n,q/100,seed); P=completion(n,rate(q))
            for gg in G:
                k=kcrit('exact_unsplit',n,PMIN[gg],1000); ts=[t for t in range(oc.t_min_int(gg,n),n+1) if sum(a>=t for a in log)>=k]; t=max(ts) if ts else None
                tot['cells']+=1; tot['changed']+=t!=d[n,q,gg]; tot['sel_split']+=d[n,q,gg] is not None; tot['sel_unsplit']+=t is not None
                tot['unsafe']+=t is not None and P[t]<PMIN[gg]
                o=oc.oracle_threshold(P,oc.t_min_int(gg,n),PMIN[gg]); tot['eq_split']+=d[n,q,gg]==o; tot['eq_unsplit']+=t==o
print(len(folders),dict(tot))
# capped rule on the 45-cell grid
from exact_analyses import law,total
for rule in ('wilson_split','exact_unsplit'):
    L=[law(completion(n,rate(q)),completion(n,rate(q)),n,gg,rule,1000,cap=n-1) for n in NS for q in QS for gg in G]; print('cap',rule,total(L))
print('collusion 5of5,4of5,3of5',[float(binom.sf(t-1,5,.2)) for t in (5,4,3,2)])
print('P at .02',completion(5,.98),'.05',completion(5,.95),'.1',completion(5,.9),'.2',completion(5,.8))
