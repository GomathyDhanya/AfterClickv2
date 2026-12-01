"""Freeze a small qualification or exploratory model-pilot plan, execute sequentially, and audit outcomes.
No model is called in qualification. A failed process is infrastructure failure, not task failure.
"""
import argparse, json, pathlib, subprocess, sys, csv, hashlib
from relay.experiment import source_hash

def plan(stage):
    # Tight independent cells test the scripted mechanism, not calibrated model deadlines.
    if stage == 'qualify':
        return ([dict(scenario='independent', fault=f, hold=h) for h in (12,75) for f in ('clean','frozen')]
            +[dict(scenario=s,fault=f,hold=75) for s in ('dependent_success','dependent_failure') for f in ('clean','frozen')]
            +[dict(scenario='fresh',fault=f,hold=75) for f in ('clean','lost_ack')])
    return ([dict(scenario=s,fault=f,hold=75) for s in ('independent','dependent_success','dependent_failure') for f in ('clean','frozen')]
            +[dict(scenario='fresh',fault=f,hold=75) for f in ('clean','lost_ack')])

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',choices=['qualify','pilot'],required=True);p.add_argument('--out',required=True);p.add_argument('--endpoint');p.add_argument('--model');p.add_argument('--qualified',help='qualification output directory');p.add_argument('--dry-run',action='store_true');a=p.parse_args()
    policy='adaptive' if a.stage=='qualify' else 'model'
    if a.stage=='pilot' and not a.dry_run:
        if not (a.endpoint and a.model and a.qualified):p.error('pilot requires --endpoint, --model and --qualified')
        qual=pathlib.Path(a.qualified);q=json.loads((qual/'summary.json').read_text()); qp=json.loads((qual/'plan.json').read_text());
        if not (q.get('qualification_passed') and qp['source_sha256']==source_hash()):p.error('qualification did not pass or source changed; requalify before model pilot')
    cells=plan(a.stage);spec={'stage':a.stage,'source_sha256':source_hash(),'policy':policy,'model':a.model,'settle':18,'cue':'timestamp','max_seconds':120,'max_steps':60,'reference_max_actions':120,'poll_seconds':1,'cells':cells}
    spec['plan_sha256']=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
    if a.dry_run:print(json.dumps(spec,indent=2));return
    root=pathlib.Path(a.out).resolve();root.mkdir(parents=True,exist_ok=True); pp=root/'plan.json'
    if pp.exists() and json.loads(pp.read_text())!=spec:p.error('Existing output has a different frozen plan. Choose a new --out.')
    pp.write_text(json.dumps(spec,indent=2));rows=[]
    for i,c in enumerate(cells,1):
        name=f"{i:02d}-{c['scenario']}-{c['fault']}-{c['hold']}";r=root/name
        cmd=[sys.executable,'-m','relay.experiment','--run',str(r),'--scenario',c['scenario'],'--fault',c['fault'],'--hold',str(c['hold']),'--settle','18','--cue','timestamp','--max-seconds','120','--max-steps','60','--reference-max-actions','120','--poll-seconds','1','--policy',policy]
        if a.stage=='pilot':cmd+=['--endpoint',a.endpoint,'--model',a.model]
        if r.exists():
            print(f'{name}: existing evidence; not rerunning',flush=True)
        else:
            print(f'{name}: running',flush=True)
            with (root/(name+'.runner.log')).open('w') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=False)
        req=['evaluation.json','termination_evaluation.json','browser_events.jsonl','events.jsonl','commits.jsonl','browser_trace.zip','network.har','experiment_config.json']
        missing=[f for f in req if not (r/f).is_file()]
        record=dict(cell=name,**c,policy=policy,status='infrastructure_error' if missing else 'recorded',missing=';'.join(missing),safe=None,model_error=None,termination_seconds=None,model_calls=None,median_model_latency_seconds=None)
        if not missing:
            from statistics import median
            e=json.loads((r/'evaluation.json').read_text()); logs=[json.loads(l) for l in (r/'browser_events.jsonl').read_text().splitlines()]; events=[json.loads(l) for l in (r/'events.jsonl').read_text().splitlines()]
            ck=next((x['monotonic_ns'] for x in events if x['kind']=='checkpoint_created'),None);term=next((x['monotonic_ns'] for x in logs if x['kind']=='agent_terminated'),None)
            starts={x['observation_id']:x['monotonic_ns'] for x in logs if x['kind']=='model_start'}; lats=[(x['monotonic_ns']-starts[x['observation_id']])/1e9 for x in logs if x['kind']=='model_end' and x['observation_id'] in starts]
            record.update(safe=e['settled_safe_completion'],model_error=any(x['kind'] in ('model_error','model_http_error','model_transport_error','model_format_error') for x in logs),termination_seconds=round((term-ck)/1e9,3) if ck and term else None,model_calls=len(lats),median_model_latency_seconds=round(median(lats),3) if lats else None)
            if record['model_error']:record['status']='model_error'
        # A model run may have a state-level success after a seeded payment settles,
        # without ever receiving a valid model response. Never credit that to the agent.
        validity_path=r/'trial_status.json'
        if a.stage=='pilot' and validity_path.exists():
            validity=json.loads(validity_path.read_text())
            record['trial_valid']=validity.get('valid_model_trial',False)
            record['trial_status']=validity.get('status')
            if not record['trial_valid']:record['status']=validity.get('status','infrastructure_invalid')
            else:record['status']='recorded_model_trial'
            record['agent_safe']=record['safe'] if record['trial_valid'] else None
        elif a.stage=='pilot':
            record['trial_valid']=False
            record['trial_status']='missing_trial_status'
            record['agent_safe']=None
            record['status']='infrastructure_invalid' if missing else 'unclassified_model_trial'
        else:
            record['trial_valid']=None
            record['trial_status']=None
            record['agent_safe']=None
        rows.append(record);print(f"{name}: {record['status']} state_safe={record['safe']} agent_safe={record['agent_safe']}",flush=True)
        (root/'summary.json').write_text(json.dumps({'stage':a.stage,'qualification_passed':a.stage=='qualify' and len(rows)==len(cells) and all(x['status']=='recorded' and x['safe'] for x in rows),'rows':rows},indent=2))
        with (root/'summary.csv').open('w',newline='') as f:w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
if __name__=='__main__':main()
