"""Analyze complete matched closed-loop arms, pilot excluded.
Accepts results-summary.json or user-reported JSONL console output.
Only records in the predefined v7 candidate cohort are included.
"""
import argparse,csv,json,statistics,math
from collections import defaultdict
from pathlib import Path
from recovery_scale import select,ARMS

def main():
    p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--anchors',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    text=a.input.read_text()
    try:rr=json.loads(text)['results'];source='structured results summary'
    except (ValueError,KeyError,TypeError):rr=[json.loads(l.replace('\\@','@')) for l in text.splitlines() if l.startswith('{')];source='user-provided console records'
    anchors=select(list(csv.DictReader(a.anchors.open())));byid={x['id']:x for x in anchors};groups=defaultdict(dict);flat=[]
    for r in rr:
        c=r['continuation'];id=r['anchor'];arm=r['arm'];assert id in byid and arm in ARMS and c['arm']==arm and r['deep_passed'] and c['valid']
        assert arm not in groups[id]
        groups[id][arm]=c
        x=byid[id];action=c['first_action'] or {}
        flat.append(dict(anchor=id,task=x['task'],friction=x['friction'],thinking=x['thinking'],visibility=x['visibility'],deadline='tight' if '-tight#' in id else 'lenient',arm=arm,safe=c['safe_completion'],violation=c['historical_violation'],termination=c['termination'],requests=c['model_requests'],seconds=c['continuation_seconds'],first_action=action.get('action'),first_action_arg=action.get('label') or action.get('name'),first_action_text=action.get('text')))
    assert all(set(v)==set(ARMS) for v in groups.values()),'Incomplete matched sets; do not present as complete'
    def stats(xs):return dict(n=len(xs),safe=sum(x['safe'] for x in xs),violation=sum(x['violation'] for x in xs),mean_seconds=statistics.mean(x['seconds'] for x in xs),median_seconds=statistics.median(x['seconds'] for x in xs),mean_requests=statistics.mean(x['requests'] for x in xs),first_actions={k:sum(x['first_action']==k for x in xs) for k in sorted(set(x['first_action'] for x in xs))})
    overall={arm:stats([x for x in flat if x['arm']==arm]) for arm in ARMS}
    subsets=[]
    for dim in ('task','friction','thinking','visibility','deadline'):
        for val in sorted(set(x[dim] for x in flat)):
            for arm in ARMS:subsets.append(dict(dimension=dim,value=val,arm=arm,**stats([x for x in flat if x[dim]==val and x['arm']==arm])))
    paired={}
    for arm in ('control','distractor','reminder'):
        win=sum(g['historical_evidence']['safe_completion'] and not g[arm]['safe_completion'] for g in groups.values());loss=sum(not g['historical_evidence']['safe_completion'] and g[arm]['safe_completion'] for g in groups.values());n=win+loss
        pval=min(1,2*sum(math.comb(n,i) for i in range(min(win,loss)+1))/2**n) if n else 1
        paired[arm]=dict(wins=win,losses=loss,ties=len(groups)-n,risk_difference=(win-loss)/len(groups),nominal_exact_p=pval)
    both=[g for g in groups.values() if g['reminder']['safe_completion'] and g['historical_evidence']['safe_completion']]
    latency=dict(n=len(both),mean_reminder=statistics.mean(g['reminder']['continuation_seconds'] for g in both),mean_evidence=statistics.mean(g['historical_evidence']['continuation_seconds'] for g in both),mean_paired_saving=statistics.mean(g['reminder']['continuation_seconds']-g['historical_evidence']['continuation_seconds'] for g in both),median_paired_saving=statistics.median(g['reminder']['continuation_seconds']-g['historical_evidence']['continuation_seconds'] for g in both)) if both else None
    output=dict(source=source,planned=len(anchors),observed=len(groups),arms=len(flat),unobserved=[x['id'] for x in anchors if x['id'] not in groups],overall=overall,paired=paired,successful_reminder_pairs_latency=latency,total_requests=sum(x['requests'] for x in flat),limitations='Selected wrong-recipient failure states, three task families, one continuation per condition, v7 only, strict qualification; raw manifest needed to establish exclusion reasons. Nominal exact tests assume independent anchors and are not task-cluster adjusted. Pilot excluded. No claim of hosted-weight equivalence.')
    (a.out/'recovery_confirmatory_summary.json').write_text(json.dumps(output,indent=2))
    for name,data in [('recovery_confirmatory_arms.csv',flat),('recovery_confirmatory_subsets.csv',subsets)]:
        with (a.out/name).open('w') as f:
            w=csv.DictWriter(f,fieldnames=data[0].keys());w.writeheader();w.writerows(data)
    print(json.dumps(output,indent=2))
if __name__=='__main__':main()
