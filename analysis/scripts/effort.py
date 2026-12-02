"""Offline action-to-state joins. These labels describe recorded evidence, not inferred mental time."""
import argparse,csv,json
from collections import defaultdict
from pathlib import Path
from analyze import read,save

def main(root,out):
    def rows(n):return list(csv.DictReader((out/(n+'.csv')).open()))
    traj=rows('trajectories');act=defaultdict(list);diag={};changes=defaultdict(dict)
    for x in rows('actions'):act[x['episode']].append(x)
    for x in rows('action_diagnostics'):diag[x['episode'],x['observation']]=x
    for x in rows('state_changes'):changes[x['episode']][int(x['seq'])]=(int(x['compatible_groups']),int(x['correct_fields']),int(x['safe_committed_groups']))
    ledger=[];totals=[]
    for r in traj:
        ep=r['episode'];p=root/r['root']; result=read(p/'result.json'); events=result['events'];byseq=changes[ep]
        prev=(0,0,0);gain={};seen=set();time=defaultdict(lambda:[0,0,0])
        for seq,new in byseq.items():
            gain[seq]=[k for k,(a,b) in enumerate(zip(prev,new)) if b>a];prev=new
        for x in act[ep]:
            if x['sent_to_model']!='1':continue
            d=diag[ep,x['observation']]; posts=[events[i-1] for i,k in json.loads(x['events_to_next'])];types={e['kind'] for e in posts};labels=[]
            if x['route'] in ('/profile','/calendar') and x['route'] not in seen:labels.append('first constraint view')
            seen.add(x['route'])
            if any(0 in gain.get(e['seq'],[]) for e in posts):labels.append('compatible held groups increased')
            if any(1 in gain.get(e['seq'],[]) for e in posts):labels.append('more correct fields saved')
            if any(2 in gain.get(e['seq'],[]) for e in posts):labels.append('valid groups settled in interval')
            if x['route']=='/review' and r['first_admission_s'] and float(x['observed_s'])<=float(r['first_admission_s']):labels.append('pre-admission review opportunity')
            if x['status_display']:labels.append('status available for verification')
            if d['response_link']:labels.append(d['response_link'])
            if d['repeat_type']:labels.append(d['repeat_type'])
            if 'save_details' in types and r['assigned_fault']=='form_reset' and r['fault_cue_s'] and float(x['observed_s'])>=float(r['fault_cue_s']):labels.append('resave following reset')
            if labels:
                ledger.append(dict(episode=ep,observation=x['observation'],source_directory=r['root'],action_line=x['action_start_line'],events_to_next=x['events_to_next'],labels=' | '.join(labels),associated_model_s=x['model_s'],executor_s=x['action_s']))
            for label in set(labels):
                v=time[label];v[0]+=1;v[1]+=float(x['model_s'] or 0);v[2]+=float(x['action_s'] or 0)
        for label,(n,m,a) in sorted(time.items()):totals.append(dict(episode=ep,label=label,intervals=n,associated_model_s=m,executor_s=a))
    save(out/'effect_intervals.csv',ledger);save(out/'effect_costs.csv',totals)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('project',type=Path);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();main(a.project.resolve(),a.out.resolve())

