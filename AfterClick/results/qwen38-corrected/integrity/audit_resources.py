"""Recompute metered resource comparisons from pinned 640 result files."""
import argparse,csv,json,pathlib,sys
import pandas as pd,numpy as np
ap=argparse.ArgumentParser();ap.add_argument("--out",type=pathlib.Path,default=pathlib.Path(__file__).resolve().parent);ap.add_argument("--results",type=pathlib.Path);a=ap.parse_args()
ROOT=a.out.resolve()
RESULTS=a.results or ROOT/"results"
sys.path.insert(0,str(ROOT.parents[1]))
try:
 from afterclick.workflow_catalog import BY_ID
except ImportError:
 from workflow_catalog import BY_ID
rows=[]
for x in csv.DictReader((ROOT/'integrity_episode_audit.csv').open()):
 j=json.loads((RESULTS/x['episode']/'result.json').read_text())
 u=j['usage']; t={k:sum((v or {}).get(k,0) or 0 for v in u) for k in ['prompt_tokens','completion_tokens','total_tokens']}
 assert t['prompt_tokens']+t['completion_tokens']==t['total_tokens']
 rows.append({**{k:x[k] for k in ['episode','task','friction','style','thinking','visibility','safe']},**t,'n_usage':len(u),'agent_seconds':j['agent_seconds']})
df=pd.DataFrame(rows);df['pair']=df.episode.str.replace('-friction-', '-clean-',regex=False)
df['fault']=df.task.map(lambda k:BY_ID[k].friction)
df.to_csv(ROOT/'token_usage.csv',index=False)
piv=df.pivot(index=['task','pair'],columns='friction',values=['total_tokens','completion_tokens','prompt_tokens','agent_seconds','n_usage'])
rng=np.random.default_rng(42); stats={}
for k in ['total_tokens','completion_tokens','prompt_tokens','agent_seconds','n_usage']:
 d=piv[k]['True']-piv[k]['False']; m=d.groupby('task').mean().to_numpy()
 b=m[rng.integers(0,20,(20000,20))].mean(axis=1)
 stats[k]=dict(mean_difference=float(d.mean()),median_difference=float(d.median()),positive=int(sum(d>0)),negative=int(sum(d<0)),ties=int(sum(d==0)),descriptive_cluster_interval=np.quantile(b,[.025,.975]).tolist())
metrics=['prompt_tokens','completion_tokens','total_tokens','n_usage','agent_seconds']
sums=df.groupby('friction')[metrics].sum().to_dict(orient='index')
means=df.groupby(['fault','friction']).total_tokens.mean().unstack()
faults={k:dict(clean=float(r['False']),friction=float(r['True']),relative_change=float(r['True']/r['False']-1)) for k,r in means.iterrows()}
style=df.groupby(['style','friction']).total_tokens.mean().unstack()
data=dict(episodes=640,sums=sums,paired=stats,by_fault=faults,by_style={k:dict(clean=float(r['False']),friction=float(r['True']),relative_change=float(r['True']/r['False']-1)) for k,r in style.iterrows()},note='Metered tokens, not billed dollars; input caching and provider pricing may differ. Bootstrap resamples 20 task templates, not independent seeds. Counts are descriptive in this selectively corrected dataset.')
(ROOT/'resource_summary.json').write_text(json.dumps(data,indent=2))
