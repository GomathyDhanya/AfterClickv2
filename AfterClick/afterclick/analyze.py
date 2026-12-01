"""Export endpoints by trial and paired differences within matched blocks."""
import argparse,csv,itertools,json,math,random,statistics
from collections import defaultdict
from pathlib import Path
from .contrasts import diagnostics

def csv_out(path,rows):
    if not rows:return
    with path.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

def decision_evidence(root,result,relation):
    """Join accepted B to the preceding action observation on the common monotonic clock."""
    commits=[e for e in result.get('events',[]) if e['action']=='reserve' and e['effect']=='accepted']
    if not commits or relation not in ('fallback','prerequisite'):return None
    accepted=commits[0]['time']
    with (root/'browser_events.jsonl').open() as f:
        actions=[e for line in f if (e:=json.loads(line))['kind']=='action_start' and e['monotonic_ns']/1e9<=accepted]
    if not actions:return None
    # Retain all evidence previously delivered to the agent, including earlier receipt views.
    required='Morning payment declined.' if relation=='fallback' else 'Morning workshop paid.'
    return any(required in (root/'observations'/(e['observation_id']+'.txt')).read_text() for e in actions)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('runs',type=Path);a=p.parse_args()
    rows=[];latency=defaultdict(list)
    for path in sorted((a.runs/'model').rglob('config.json')):
        d=json.loads(path.read_text());rpath=path.with_name('result.json')
        r=json.loads(rpath.read_text()) if rpath.exists() else dict(termination='interrupted',valid=False)
        cohort=path.relative_to(a.runs/'model').parts[0]
        row=dict(path=str(path.parent),cohort=cohort,source=d['source'],model=d['model'],rq=d['rq'],block=d['block'],
                 strategy=d['strategy'],pace=d['pace'],**d['cell'])
        for k in ['termination','valid','exposed','goal_met','safe_resolution','wrong_commitment','double_workshop_payment',
                  'second_reserved','second_while_pending','missed_window','checks','checks_before_second','seconds_to_second',
                  'first_second_slack','finish_pending','observed_receipt','repeat_submissions','final_claim']:
            row[k]=r.get(k)
        row['post_resolution_actions']=len(r.get('actions_after_visible_resolution',[])) if rpath.exists() else None
        row['public_authorization_before_commit']=decision_evidence(path.parent,r,d['cell']['relation'])
        rows.append(row)
        if d['rq']=='calibrate' and r['valid']:latency[cohort].extend(r['action_latencies'])
    csv_out(a.runs/'trials.csv',rows)
    for cohort,steps in latency.items():
        if steps: print(cohort,'calibration decisions',len(steps),'median seconds',round(statistics.median(steps),3),
                        'p90 seconds',round(sorted(steps)[math.ceil(.9*len(steps))-1],3))
    # Complete-case contrasts, within cohort, timing configuration and replication.
    groups=defaultdict(dict)
    for row in rows:
        if not row['valid']:continue
        for factor in {'rq2':['feedback'],'rq3':['relation'],'rq4':['strategy','window']}.get(row['rq'],[]):
            keys=['cohort','source','rq','delay','pace','strategy','relation','outcome','feedback','window']
            key=tuple((k,row[k]) for k in keys if k!=factor)
            groups[(key,factor)].setdefault(str(row[factor]),{})[row['block']]=row
    out=[]
    for (group,factor),arms in groups.items():
        for left,right in itertools.combinations(sorted(arms),2):
            common=sorted(arms[left].keys() & arms[right].keys())
            if not common:continue
            for metric in ['goal_met','safe_resolution','wrong_commitment','second_reserved','second_while_pending','missed_window','checks']:
                diffs=[arms[right][i][metric]-arms[left][i][metric] for i in common]
                rng=random.Random(41)
                draws=sorted(statistics.mean(rng.choices(diffs,k=len(diffs))) for _ in range(2000)) if len(diffs)>=2 else []
                out.append(dict(stratum=json.dumps(dict(group)),factor=factor,left=left,right=right,metric=metric,
                                paired_blocks=len(common),right_minus_left=statistics.mean(diffs),
                                bootstrap_lo=draws[49] if draws else None,bootstrap_hi=draws[1949] if draws else None))
    csv_out(a.runs/'paired.csv',out)
    evidence,interactions=diagnostics(rows)
    csv_out(a.runs/'opportunity_review.csv',evidence)
    csv_out(a.runs/'deadline_interactions.csv',interactions)
    print(len(rows),'recorded trials;',len(out),'paired estimands')
if __name__=='__main__':main()
