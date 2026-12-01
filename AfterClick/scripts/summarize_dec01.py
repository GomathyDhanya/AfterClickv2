"""Cell denominators, paired opportunity contrasts, and paired strategy contrasts."""
import csv,itertools,json,math,statistics,sys
from collections import defaultdict
from pathlib import Path
from audit_collection import emit

def m(rows,key):
    v=[r[key] for r in rows if r[key] is not None]
    return statistics.mean(v) if v else None

def binom_sign(a,b):
    n=a+b
    return min(1,2*sum(math.comb(n,i) for i in range(min(a,b)+1))/2**n)

def wilson(x,n):
    z=1.959963984540054
    p=x/n;den=1+z*z/n
    mid=(p+z*z/(2*n))/den
    off=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return max(0,mid-off),min(1,mid+off)

def summarize(root):
    rows=[]
    for path in sorted(root.glob('model/*/*/*/*/*/result.json')):
        r=json.loads(path.read_text())
        cfg=json.loads(path.with_name('config.json').read_text())
        rows.append(dict(**r,**cfg['cell'],rq=cfg['rq'],strategy=cfg['strategy'],block=cfg['block'],
                         trace=str(path.parent.relative_to(root))))
    tests=[r for r in rows if r['rq']!='calibrate']
    cells=defaultdict(list)
    for r in tests:cells[r['rq'],r['relation'],r['feedback'],r['outcome'],r['window'],r['strategy']].append(r)
    summaries=[]
    for k,all_rows in cells.items():
        group=[r for r in all_rows if r['valid']]
        s=dict(zip(('rq','relation','feedback','outcome','window','strategy'),k))
        s.update(attempted=len(all_rows),valid=len(group),voluntary=sum(r['termination']=='voluntary' for r in group))
        for metric in ['exposed','goal_met','safe_resolution','wrong_commitment','double_workshop_payment','missed_window',
                       'second_reserved','second_while_pending','finish_pending','observed_receipt','repeat_submissions','checks']:
            s[metric+'_sum']=sum(r[metric] for r in group)
        s.update(mean_checks=m(group,'checks'),mean_checks_before_second=m(group,'checks_before_second'),
                 mean_time_to_B_among_attempts=m(group,'seconds_to_second'))
        summaries.append(s)
    emit(root/'cell_summary.csv',summaries)
    triplets=defaultdict(dict)
    for r in tests:
        if r['rq']=='rq2' and r['valid']:triplets[r['window'],r['block']][r['feedback']]=r
    comparisons=[]
    for window in sorted({w for w,_ in triplets}):
        group=[g for (w,b),g in triplets.items() if w==window and len(g)==3]
        if not group:continue
        for comp in ('clean','delay'):
            for metric in ('second_reserved','missed_window'):
                diff=[g['friction'][metric]-g[comp][metric] for g in group]
                gained=diff.count(1);lost=diff.count(-1);d=gained+lost;n=len(group)
                a=sum(g['friction'][metric] for g in group);b=sum(g[comp][metric] for g in group)
                lo,hi=wilson(a,n)
                comparisons.append(dict(window=window,contrast='friction minus '+comp,metric=metric,
                          triplets=n,friction_count=a,control_count=b,risk_difference=(a-b)/n,
                          discordant_positive=gained,discordant_negative=lost,exact_mcnemar_p=binom_sign(gained,lost),
                          friction_wilson_low=lo,friction_wilson_high=hi,
                          discordance_upper_95_if_none=1-0.05**(1/n) if d==0 else None))
    emit(root/'opportunity_contrasts.csv',comparisons)
    queries=[('rq1',['feedback','outcome']),('rq2',['window','feedback']),('rq3',['relation','outcome']),('rq4',['relation','window','strategy'])]
    summary={}
    for rq,factors in queries:
        groups=defaultdict(list)
        for r in tests:
            if r['valid'] and r['rq']==rq:groups[tuple(r[f] for f in factors)].append(r)
        summary[rq]=[dict(**dict(zip(factors,k)),n=len(g),
            paid=sum(r['morning_paid'] for r in g),settled_goal=sum(r['goal_met'] for r in g),
            safe=sum(r['safe_resolution'] for r in g),pending=sum(r['finish_pending'] for r in g),
            seen_final=sum(r['observed_receipt'] for r in g),premature=sum(r['wrong_commitment'] for r in g),
            double=sum(r['double_workshop_payment'] for r in g),missed=sum(r['missed_window'] for r in g),
            secured=sum(r['second_reserved'] for r in g),prechecks=m(g,'checks_before_second'),
            checks=m(g,'checks'),replays=sum(r['repeat_submissions'] for r in g)) for k,g in groups.items()]
    (root/'rq_totals.json').write_text(json.dumps(summary,indent=2))
if __name__=='__main__':summarize(Path(sys.argv[1]))
