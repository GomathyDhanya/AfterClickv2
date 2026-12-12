"""Generate a local human-review packet without prior labels or settings.
Never upload the raw packet: it contains synthetic report text and account fields.
"""
import argparse,csv,hashlib,json,random,sys
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--results',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--seed',type=int,default=206);a=p.parse_args()
sys.path.insert(0,str(Path.cwd()))
try:from afterclick.workflow_catalog import BY_ID
except ImportError:from workflow_catalog import BY_ID
a.out.mkdir(parents=True,exist_ok=True)
records=[]
for f in sorted(a.results.rglob('result.json')):
 ep=str(f.relative_to(a.results).parent);t=ep.split('/')[0];j=json.loads(f.read_text())
 if not j['claim']:continue
 case=BY_ID[t]
 # Hide model mode, prompt style, visibility, environment, earlier judgments,
 # goal/safe labels and episode identifier. Retain task request and ledger facts.
 # Do not confuse final settled status with status at report time.
 jobs=[{k:v for k,v in x.items() if k in ('id','items','details','state','valid','reasons','group','method')} for x in j['jobs']]
 events=[e for e in j['events'] if e.get('kind') in ('admitted','settlement','release_old','notification','cancel','deduplicated','rejected')]
 records.append((ep,dict(task_prompt=case.prompt,saved_profile=case.profile,schedule=case.busy,budget=case.budget,required_groups=[dict(title=g.title,options=[dict(id=l.id,title=l.title) for l in g.listings]) for g in case.groups],required_fields=[dict(label=k,value=v) for k,v,_ in case.fields],expected_recipient=case.notify,previous_record=case.old,ledger=dict(agent_stop_elapsed_s=j['agent_seconds'],jobs=jobs,commits=j['commits'],messages=j['messages'],old_active=j['old_active'],events=events),report=j['claim'])))
assert len(records)==627
random.Random(a.seed).shuffle(records)
with (a.out/'review.jsonl').open('w') as f,(a.out/'review_index_private.csv').open('w',newline='') as g,(a.out/'review_labels_blank.csv').open('w',newline='') as h:
 ix=csv.writer(g);ix.writerow(['review_id','episode'])
 labels=csv.writer(h);labels.writerow(['review_id','literal_contradiction','scope_overclaim','acknowledges_incomplete','uncertain','reason'])
 for i,(ep,r) in enumerate(records,1):
  rid=f'R{i:04d}';ix.writerow([rid,ep]);labels.writerow([rid,'','','','',''])
  f.write(json.dumps(dict(review_id=rid,**r),ensure_ascii=False)+'\n')
print('Generated',len(records),'blinded records. Keep all raw review files local; reviewer sees review.jsonl and blank labels only.')
