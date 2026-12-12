#!/usr/bin/env python3
"""Read-only gate for candidate recovery anchors. No state restoration, browser or model calls."""
import argparse,csv,gzip,hashlib,io,json,zipfile
from pathlib import Path
from collections import Counter,defaultdict

SOURCE_SHA='f1180f06675563d4935947939211f7c744648989ae8c49aba1c9280d0de74e1c'
GROUPS={'B03':3,'M01':3,'M02':3,'M03':3}
def id_of(r):return r['episode']+'#'+r['observation_id']

def main():
 p=argparse.ArgumentParser();p.add_argument('--decisions',type=Path,required=True);p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 op=gzip.open if a.decisions.suffix=='.gz' else open
 hasher=hashlib.sha256();rows=defaultdict(list)
 with op(a.decisions,'rb') as f:
  for line in f:hasher.update(line);r=json.loads(line);rows[r['episode']].append(r)
 assert hasher.hexdigest()==SOURCE_SHA and len(rows)==640
 with zipfile.ZipFile(a.archive) as z:
  name=[n for n in z.namelist() if n.endswith('/core/memory.csv')];assert len(name)==1
  anchors=[r for r in csv.DictReader(io.StringIO(z.read(name[0]).decode())) if r['arm']=='native']
 assert len(anchors)==35 and len({r['episode'] for r in anchors})==35
 out=[]
 for anchor in anchors:
  ep=anchor['episode'];rr=sorted(rows[ep],key=lambda r:r['step']); r=next(r for r in rr if id_of(r)==anchor['id']); s=r['private_states']['after_observation'];b=r['budget'];t=r['task']; active=[c for c in s['commits'] if not c['cancelled']]; groups={x['g'] for c in active if c['valid'] for x in c['items']}; pending=sum(j['state']=='pending' for j in s['jobs']); prior=[x for x in rr if x['step']<r['step']]
  stage_ok=(not s['historical_violation'] and len(groups)==GROUPS[t] and not s['old_active'] and not s['messages'] and pending==0 and all(c['valid'] for c in active) and b['workflow_remaining_s']>0 and b['steps_remaining']>=2 and all(not x['irreversible_events'] for x in prior))
  out.append(dict(id=anchor['id'],episode=ep,task=t,style=anchor['style'],thinking=anchor['thinking'],friction=anchor['friction'],visibility=anchor['visibility'],step=r['step'],request_line=r['request_line'],harness_version=r['conditions']['harness_version'],workflow_remaining_s=b['workflow_remaining_s'],execution_remaining_s=b['execution_remaining_s'],steps_remaining=b['steps_remaining'],committed_groups=len(groups),expected_groups=GROUPS[t],pending_jobs=pending,old_active=s['old_active'],earlier_messages=len(s['messages']),historical_violation=s['historical_violation'],all_active_commits_valid=all(c['valid'] for c in active),recorded_action=r['action']['action'],snapshot_gate=stage_ok,restoration_verified=False))
 out.sort(key=lambda r:(r['task'],-r['workflow_remaining_s'],r['id']))
 # Choose two per task from gate-passing anchors; prioritize distinct friction/visibility when possible.
 pilot=[]
 for task in sorted(GROUPS):
  pool=[r for r in out if r['task']==task and r['snapshot_gate']]
  if pool:
   first=pool[0];pilot.append(first['id']);pool=pool[1:]
   if pool:pilot.append(max(pool,key=lambda r:(int(r['friction']!=first['friction'])+int(r['visibility']!=first['visibility']),r['workflow_remaining_s']))['id'])
 for r in out:r['pilot_candidate']=r['id'] in pilot
 with (a.out/'recovery_anchor_audit.csv').open('w') as f:w=csv.DictWriter(f,fieldnames=out[0].keys());w.writeheader();w.writerows(out)
 summary=dict(anchors=len(out),snapshot_gate_pass=sum(x['snapshot_gate'] for x in out),pilot_candidates=pilot,by_task=dict(Counter(x['task'] for x in out)),remaining_workflow_s=[min(x['workflow_remaining_s'] for x in out),max(x['workflow_remaining_s'] for x in out)],remaining_steps=[min(x['steps_remaining'] for x in out),max(x['steps_remaining'] for x in out)],restoration_verified=0,caveat='Snapshot gate is not a proof of browser restore, feasibility, or safe completion. Must validate DOM, form values, full history, clock and prior event ledger before paid continuation.')
 (a.out/'recovery_anchor_summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
