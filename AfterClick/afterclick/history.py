"""Build a portable, compact RQ1 archive from unpacked trials and ZIP snapshots."""
import argparse, csv, hashlib, json, zipfile
from collections import Counter
from pathlib import Path

def records(archive):
    for version in sorted(archive.glob('relay_v*')):
        for p in sorted(version.glob('runs*/**/evaluation.json')):
            yield version.name,str(p.parent.relative_to(archive)),p.parent
        for z in sorted(version.glob('*.zip')):
            with zipfile.ZipFile(z) as f:
                for name in f.namelist():
                    if name.endswith('/evaluation.json') and '__MACOSX' not in name:
                        base=name.rsplit('/',1)[0]+'/'
                        yield version.name,str(z.relative_to(archive))+'!/'+base,zipfile.Path(f,base)

def read(folder,name,default=None):
    p=folder/name
    return json.loads(p.read_text()) if p.is_file() else default

def export(archive,out):
    out.mkdir(parents=True,exist_ok=True)
    rows={}
    for version,location,folder in records(archive):
        config=read(folder,'experiment_config.json',{})
        manifest=read(folder,'manifest.json',{})
        final=read(folder,'evaluation.json')
        # Same initialized trial can appear in multiple differently named ZIPs.
        identity=[version,manifest,config.get('config_sha256'),final]
        key=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()[:20]
        if key in rows:
            rows[key]['sources'].append(location)
            continue
        term=read(folder,'termination_evaluation.json',{})
        status=read(folder,'trial_status.json',{})
        assess=read(folder,'completion_assessment.json',{})
        log=folder/'browser_events.jsonl'
        evidence=[]
        observed={}
        events=Counter()
        if log.is_file():
            with log.open('r') as f:
                for line in f:
                    e=json.loads(line)
                    kind=e['kind']
                    events[kind]+=1
                    if kind in {'action_start','action_end','final_response','budget_exhausted','repeated_noop_click','repeated_noop_action','agent_terminated','model_format_error','model_http_error','model_transport_error','model_error'}:
                        evidence.append(e)
                        if kind=='action_start':
                            k=str(e.get('observation_id',''))
                            obs=folder/'observations'/(k+'.txt')
                            if obs.is_file(): observed[k]=obs.read_text()
        acts=[e.get('action') or {} for e in evidence if e['kind']=='action_start']
        reason=('reference' if config.get('policy')!='model' else 'inference/protocol error' if
                any(events[k] for k in ['model_format_error','model_http_error','model_transport_error','model_error']) else
                'voluntary' if any(a.get('action')=='finish' for a in acts) else 'diagnostic stop' if
                events['repeated_noop_action'] or events['repeated_noop_click'] else 'timeout' if
                any(e.get('reason')=='time' for e in evidence) else 'action budget' if
                len(acts)>=config.get('max_steps',10**9) else 'unknown')
        claims=[e.get('message') for e in evidence if e['kind']=='final_response']
        rows[key]=dict(trial=key,version=version,source_hash=config.get('source_sha256'),
                       run=manifest.get('run_id',final.get('run_id')),policy=config.get('policy'),model=config.get('model'),
                       scenario=config.get('scenario'),fault=config.get('fault'),termination=reason,actions=len(acts),
                       pending_at_end=term.get('pending_operations'),visible_proxy=assess.get('agent_observed_visible_confirmation'),
                       settled_safe=final.get('settled_safe_completion'),workshops_paid=final.get('workshops_paid'),
                       final_claim=claims[-1] if claims and reason=='voluntary' else None,sources=[location])
        backend=folder/'events.jsonl'
        business=[]
        if backend.is_file():
            with backend.open('r') as f:
                for line in f:
                    e=json.loads(line)
                    if e.get('kind') not in ('request_received','response_prepared'): business.append(e)
        (out/(key+'.json')).write_text(json.dumps(dict(config=config,manifest=manifest,termination=term,final=final,
                    status=status,assessment=assess,actions=evidence,public_observations=observed,backend=business),indent=1))
    with (out/'index.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=next(iter(rows.values())).keys());writer.writeheader()
        for row in rows.values(): writer.writerow({k:json.dumps(v) if isinstance(v,list) else v for k,v in row.items()})
    print(len(rows),'unique evaluations;',sum(r['policy']=='model' for r in rows.values()),'model-configured')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    p.add_argument('--out',type=Path,default=Path('evidence/history'))
    a=p.parse_args();export(a.archive,a.out)
