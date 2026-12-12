"""Metered continuation cost; no new inference."""
import argparse, hashlib, json, tarfile
from pathlib import Path
import pandas as pd
p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
assert hashlib.sha256(a.archive.read_bytes()).hexdigest()=='f9b424396032026f8cddc45d5e12b3d3cb0a55a0cb9914c2ca75308b9f464108'
rows=[]
with tarfile.open(a.archive) as t:
 for m in t:
  if not m.name.endswith('/continuation/result.json'):continue
  j=json.load(t.extractfile(m));assert j['valid']
  u={k:sum(v[k] for v in j['usage']) for k in ('prompt_tokens','completion_tokens','total_tokens')}
  assert u['total_tokens']==u['prompt_tokens']+u['completion_tokens']
  assert j['prior_tokens']+u['total_tokens']==j['total_tokens_including_prefix']
  rows.append(dict(anchor=j['anchor'],arm=j['arm'],safe=j['safe_completion'],requests=j['model_requests'],seconds=j['continuation_seconds'],**u))
d=pd.DataFrame(rows);assert len(d)==104 and d.anchor.nunique()==26 and not d.duplicated(['anchor','arm']).any()
a.out.mkdir(parents=True,exist_ok=True);d.to_csv(a.out/'recovery_resource_arms.csv',index=False)
summary=d.groupby('arm').agg(n=('safe','size'),safe=('safe','sum'),mean_tokens=('total_tokens','mean'),sum_tokens=('total_tokens','sum'),mean_output_tokens=('completion_tokens','mean'),mean_requests=('requests','mean')).to_dict(orient='index')
for v in summary.values():v['tokens_per_safe_completion']=v['sum_tokens']/v['safe'] if v['safe'] else None
r=d[d.arm=='reminder'].set_index('anchor');e=d[d.arm=='historical_evidence'].set_index('anchor');r=r[r.safe];e=e.loc[r.index];assert len(r)==17 and e.safe.all()
delta=e.total_tokens-r.total_tokens
s=dict(arms=summary,both_safe=dict(n=len(r),mean_reminder=float(r.total_tokens.mean()),mean_evidence=float(e.total_tokens.mean()),mean_saving=float(-delta.mean()),relative_saving=float(1-e.total_tokens.sum()/r.total_tokens.sum()),evidence_cheaper=int((delta<0).sum())),limitations='Continuation tokens only; selected qualified states; both-safe subset descriptive, not randomized population estimate; input-cache pricing unknown. Unsafe controls terminate faster and cheaper, so lower cost alone is not success.')
(a.out/'recovery_resource_summary.json').write_text(json.dumps(s,indent=2));print(json.dumps(s,indent=2))
