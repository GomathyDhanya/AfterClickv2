"""Reconstruct time and provider token usage offline from the recorded model responses."""
from collections import defaultdict
from pathlib import Path
import csv, itertools, json, statistics, zipfile

OUT=Path(__file__).resolve().parent
PROJECT=OUT.parents[1]
LIVE=PROJECT/'study-2026-12-01'

def load(p):
    with p.open() as f:return list(csv.DictReader(f))

def write(name,rows):
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def measure(f):
    counts=defaultdict(int); totals=defaultdict(int)
    capture_start=last_end=None;starts={}
    model=tool=wait=capture=0;actions={}
    for line in f:
        e=json.loads(line);kind=e['kind'];ns=e.get('monotonic_ns');k=e.get('observation_id')
        if kind=='observation' and ns and 'capture_started_ns' in e:
            begin=e['capture_started_ns']
            if capture_start is None:capture_start=begin
            capture+=ns-begin
        if kind=='model_start':starts[k]=ns
        if kind=='model_end':
            counts['calls']+=1
            if k in starts:model+=ns-starts[k]
            u=e.get('response',{}).get('usage') or {}
            for key in ('prompt_tokens','completion_tokens','total_tokens','reasoning_tokens'):
                if u.get(key) is not None:
                    counts[key]+=1;totals[key]+=u[key]
            for key in ('cached_tokens','image_tokens'):
                d=u.get('prompt_tokens_details') or {}
                if d.get(key) is not None:
                    counts[key]+=1;totals[key]+=d[key]
        if kind=='action_start':actions[e.get('action_id')]=(ns,(e.get('action') or {}).get('action'))
        if kind=='action_end':
            last_end=ns;aid=e.get('action_id')
            if aid in actions:
                start,act=actions[aid];tool+=ns-start
                if act=='wait':wait+=ns-start
    cols={k:(totals[k] if counts['calls'] and counts[k]==counts['calls'] else None)
          for k in ('prompt_tokens','completion_tokens','total_tokens','reasoning_tokens','cached_tokens','image_tokens')}
    return dict(calls=counts['calls'],active_s=(last_end-capture_start)/1e9 if last_end and capture_start else None,
                model_s=model/1e9,tool_s=tool/1e9,wait_s=wait/1e9,capture_s=capture/1e9,**cols)

def main():
    rows=[]
    for a in load(LIVE/'trace_audit.csv'):
        if a['rq']=='calibrate':continue
        with (LIVE/a['trial']/'browser_events.jsonl').open() as f: measured=measure(f)
        assert measured['calls']==int(a['actions'])
        assert measured['total_tokens']==measured['prompt_tokens']+measured['completion_tokens']
        rows.append({**{k:a[k] for k in ('trial','rq','block','strategy','relation','outcome','feedback','window','termination','checks','longest_consecutive_waits','safe','missed_window')},**measured})
    assert len(rows)==552 and sum(r['calls'] for r in rows)==4301
    write('time_tokens_live.csv',rows)
    groups=defaultdict(list)
    for r in rows:
        groups[r['rq'],r['strategy'],r['relation'],r['outcome'],r['window'],r['feedback']].append(r)
    cells=[]
    for key,g in sorted(groups.items()):
        c=dict(zip(('rq','strategy','relation','outcome','window','feedback'),key));c['n']=len(g)
        for m in ('calls','active_s','model_s','tool_s','capture_s','wait_s','prompt_tokens','completion_tokens','total_tokens'):
            c[m+'_median']=statistics.median(r[m] for r in g);c[m+'_mean']=statistics.mean(r[m] for r in g)
        cells.append(c)
    write('time_tokens_cells.csv',cells)
    archived=[]
    with zipfile.ZipFile(PROJECT/'evidence/originals.zip') as z:
        for r in load(PROJECT/'evidence/trajectory_audit.csv'):
            if r['policy']!='model':continue
            with z.open('trials/'+r['trial']+'/browser_events.jsonl') as f: m=measure(f)
            packet=json.loads((PROJECT/'evidence/history'/(r['trial']+'.json')).read_text())
            act=[e['action'] for e in packet['actions'] if e['kind']=='action_start']
            waits=[a for a in act if a['action']=='wait']
            longest=max((sum(1 for _ in group) for wait,group in itertools.groupby(act,key=lambda a:a['action']=='wait') if wait),default=0)
            archived.append({**{k:r[k] for k in ('version','trial','run','termination','termination_s','actions','pending_terminal','claim_code')},
                             'wait_calls':len(waits),'requested_wait_s':sum(a['seconds'] for a in waits),
                             'longest_consecutive_waits':longest,
                             **{k:m[k] for k in ('calls','prompt_tokens','completion_tokens','total_tokens')}})
    write('time_tokens_historical.csv',archived)
if __name__=='__main__':main()
