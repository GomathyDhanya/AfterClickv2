"""Exploratory task-level factorial contrasts and within-task field comparisons."""
import argparse,csv,itertools,random
from collections import defaultdict
from pathlib import Path
from statistics import mean
import numpy as np
from analyze import save
factors={'style':['natural','guided'],'mode':['nonthinking','thinking'],'env':['clean','friction'],'pressure':['tight','lenient']}
metrics=['safe','goal','violation','debt','irreversible','peak_fraction','full_basket','correct_details_ever','jobs','valid_commits','invalid_commits','duplicate_jobs','profile_seen','calendar_seen','local_repair','confirmed_seen','agent_s','model_s','total_tokens','completion_tokens','reasoning_tokens','actions','no_progress_repeat','poststop_first_violation','outcome_overclaim','protocol_stop','step_stop']
def main(out):
    data=list(csv.DictReader((out/'trajectories.csv').open())); contracts=[];strata=[];bytask=[];pairs=[];fgresults=[]
    for r in data:
        r.update(profile_seen=bool(r['profile_first_s']),calendar_seen=bool(r['calendar_first_s']),local_repair=r['locally_corrected'],poststop_first_violation=r['after_stop_first_violation'],outcome_overclaim=r['claim_scope']=='asserts outcome' and r['safe']=='0',protocol_stop=r['termination']=='agent_protocol_error',step_stop=r['termination']=='step_limit')
    tasks=sorted({r['task'] for r in data});rng=np.random.default_rng(741);ids=rng.integers(0,len(tasks),size=(10000,len(tasks)))
    for n in range(1,5):
        for fs in itertools.combinations(factors,n):
            effects=[]
            for task in tasks:
                rows=[r for r in data if r['task']==task]
                # The 2**n signed marginal means produce a difference of differences.
                scale=2**n/len(rows);v=np.zeros(len(metrics))
                for r in rows:
                    sign=np.prod([1 if r[f]==factors[f][1] else -1 for f in fs])
                    v+=sign*np.array([float(r[m]) for m in metrics])*scale
                effects.append(v)
                for m,x in zip(metrics,v):bytask.append(dict(task=task,contrast=' x '.join(fs),metric=m,difference=x))
            est=np.array(effects);boot=est[ids].mean(axis=1);ci=np.percentile(boot,[2.5,97.5],axis=0)
            for j,m in enumerate(metrics):
                contracts.append(dict(contrast=' x '.join(fs),metric=m,task_count=len(tasks),difference=est[:,j].mean(),task_boot_low=ci[0,j],task_boot_high=ci[1,j],positive_tasks=int((est[:,j]>1e-9).sum()),negative_tasks=int((est[:,j]<-1e-9).sum()),zero_tasks=int((abs(est[:,j])<=1e-9).sum()),min_leave_one_task_out=min((est[:,j].sum()-v)/(len(tasks)-1) for v in est[:,j]),max_leave_one_task_out=max((est[:,j].sum()-v)/(len(tasks)-1) for v in est[:,j])))
    for f in factors:
        other=[k for k in factors if k!=f]
        match=defaultdict(dict)
        for r in data:match[(r['task'],*(r[k] for k in other))][r[f]]=r
        for g,x in match.items():
            lo,hi=[x[v] for v in factors[f]]
            pairs.append(dict(task=g[0],factor=f,low_episode=lo['episode'],high_episode=hi['episode'],**{m:float(hi[m])-float(lo[m]) for m in metrics}))
    for keys in [list(factors),['task'],['style','mode'],['style'],['mode'],['env'],['pressure'],['assigned_fault']]:
        grouped=defaultdict(list)
        for r in data:grouped[tuple(r[k] for k in keys)].append(r)
        for v,g in sorted(grouped.items()):
            strata.append(dict(group_by='+'.join(keys),**dict(zip(keys,v)),n=len(g),tasks=len(set(r['task'] for r in g)),**{m:mean(float(r[m]) for r in g) for m in metrics}))
    fields=list(csv.DictReader((out/'field_grounding.csv').open()));groups=defaultdict(lambda:defaultdict(list))
    for row in fields:
        task=row['episode'].split('/')[0];groups[task,row['field']][row['source_state']].append(int(row['exact']))
    for (task,field),g in sorted(groups.items()):
        a=g['profile in input'];b=g['previously seen, absent now']
        if a and b:fgresults.append(dict(task=task,field=field,in_window=len(a),aged_out=len(b),accuracy_in=mean(a),accuracy_out=mean(b),difference=mean(a)-mean(b)))
    for f,rows in [('contrasts',contracts),('task_contrasts',bytask),('matched_pairs',pairs),('conditions',strata),('matched_fields',fgresults)]:save(out/(f+'.csv'),rows)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,required=True);main(ap.parse_args().out)

