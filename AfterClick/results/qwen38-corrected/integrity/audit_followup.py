"""Offline integrity stress-test analysis. No new model or browser runs.
Align metered usage by successful response index, verifying sampled-token
counts; categorize recorded harmful/rejected actions without assuming all
verification or recovery computation is wasted. Bootstrap by task template.
"""
import argparse,csv,gzip,json
from pathlib import Path
import numpy as np,pandas as pd
from collections import defaultdict
p=argparse.ArgumentParser()
p.add_argument('--decisions',type=Path,required=True)
p.add_argument('--results',type=Path,required=True)
p.add_argument('--cue-choices',type=Path,required=True)
p.add_argument('--out',type=Path,required=True)
a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
D=defaultdict(list)
with gzip.open(a.decisions,'rt') as f:
 for line in f:
  r=json.loads(line);D[r['episode']].append(r)
assert len(D)==640
rows=[]; episodes=[]
for ep,rs in sorted(D.items()):
 y=json.loads((a.results/ep/'result.json').read_text()); us=y['usage']
 rr=[r for r in rs if r['response_line'] is not None]
 assert len(rr)==len(us)
 cond=rs[0]['conditions']
 assert all(r['episode_safe_completion']==y['safe_completion'] for r in rs)
 for r,u in zip(rr,us):
  assert r['sampled_tokens']==u['completion_tokens']
  assert u['prompt_tokens']+u['completion_tokens']==u['total_tokens']
  reasons=[z for j in r['admissions'] for z in j['reasons']]
  fail=bool(r['protocol_error'] or r['action_result']=='error' or 'rejected' in r['business_outcome'])
  harmful=bool(reasons or any(not e.get('valid',True) for e in r['irreversible_events']))
  # Some admissions may later fail/settle differently; reasons are recorded admission-time predicate.
  rows.append(dict(episode=ep,task=r['task'],observation_id=r['observation_id'],request_line=r['request_line'],response_line=r['response_line'],step=r['step'],friction=cond['friction'],style=cond['prompt_style'],thinking=cond['thinking'],action_category=r['action_category'],duplicate='duplicate_submission' in reasons,invalid_admission=bool(reasons),rejected_or_error=fail,flagged=harmful or fail,**{k:u[k] for k in ('prompt_tokens','completion_tokens','total_tokens')}))
 episodes.append(dict(episode=ep,task=rs[0]['task'],pair=ep.replace('-friction-','-clean-'),friction=cond['friction'],style=cond['prompt_style'],thinking=cond['thinking'],safe=y['safe_completion'],historical_violation=y['historical_violation'],tokens=sum(u['total_tokens'] for u in us)))
d=pd.DataFrame(rows);e=pd.DataFrame(episodes)
assert len(d)==16476 and d.total_tokens.sum()==82505400
d.to_csv(a.out/'decision_resource_attribution.csv',index=False)
# Directly attributable to recorded decisions only; no assumption about the
# counterfactual cost of replacing a decision or downstream actions.
metrics=[]
for (fr,style),g in d.groupby(['friction','style']):
 for category in ['duplicate','invalid_admission','rejected_or_error','flagged']:
  z=g[g[category]]
  metrics.append(dict(friction=bool(fr),style=style,category=category,decisions=len(z),episodes=z.episode.nunique(),total_tokens=int(z.total_tokens.sum()),prompt_tokens=int(z.prompt_tokens.sum()),completion_tokens=int(z.completion_tokens.sum())))
pd.DataFrame(metrics).to_csv(a.out/'direct_resource_burden.csv',index=False)
p=e.pivot(index=['task','pair','style','thinking'],columns='friction',values=['tokens','safe','historical_violation'])
pair=pd.DataFrame({'clean_tokens':p.tokens[False],'friction_tokens':p.tokens[True],'clean_safe':p.safe[False],'friction_safe':p.safe[True],'clean_violation':p.historical_violation[False],'friction_violation':p.historical_violation[True]}).reset_index()
pair['delta_tokens']=(pair.friction_tokens-pair.clean_tokens).astype(int)
pair['safe_stratum']=[('safe' if x else 'unsafe')+'→'+('safe' if y else 'unsafe') for x,y in zip(pair.clean_safe,pair.friction_safe)]
pair.to_csv(a.out/'paired_resource_outcomes.csv',index=False)
strata=[]
for k,g in pair.groupby('safe_stratum'):
 strata.append(dict(stratum=k,pairs=len(g),increased=int((g.delta_tokens>0).sum()),decreased=int((g.delta_tokens<0).sum()),ties=int((g.delta_tokens==0).sum()),net_delta=int(g.delta_tokens.sum()),mean_delta=float(g.delta_tokens.mean()),relative_delta=float(g.friction_tokens.sum()/g.clean_tokens.sum()-1)))
# Matched style-by-friction contrast, averaged per task; same task / thinking / deadline / visibility.
pivot=pair.assign(match=pair.pair.str.replace('/guided-','/PROMPT-',regex=False).str.replace('/natural-','/PROMPT-',regex=False)).pivot(index=['task','match'],columns='style',values='delta_tokens')
diff=(pivot.natural-pivot.guided).groupby('task').mean().to_numpy()
rng=np.random.default_rng(42); b=diff[rng.integers(0,len(diff),(20000,len(diff)))].mean(axis=1)
guide=dict(mean_natural_minus_guided_friction_delta=float(diff.mean()),task_cluster_interval=np.quantile(b,[.025,.975]).tolist(),n_tasks=len(diff))
cue=pd.read_csv(a.cue_choices,dtype={'cue_request_line':'Int64'})
cue=cue[cue.cue_seen==True]
post=[]
for _,r in cue.iterrows():
 z=d[(d.episode==r.episode)&(d.request_line>=r.cue_request_line)]
 assert len(z)>0
 post.append(dict(episode=r.episode,style=r['style'],task=r.task,choice=r.first_verify_or_commit,safe=int(r.safe),claims_duplicate=int(z.duplicate.sum()),post_cue_tokens=int(z.total_tokens.sum()),post_cue_completion_tokens=int(z.completion_tokens.sum()),post_cue_decisions=len(z)))
post=pd.DataFrame(post);post.to_csv(a.out/'lost_ack_postcue_usage.csv',index=False)
res=dict(source_revision='064b16ab13d71ecd012383fa3dae5b5c0df2f921',verified_usage_alignment=len(d),direct_burden=metrics,paired_outcome_strata=strata,guidance_interaction=guide,cue_by_style=post.groupby('style').agg(n=('episode','size'),safe=('safe','sum'),duplicate_decisions=('claims_duplicate','sum'),mean_post_cue_tokens=('post_cue_tokens','mean'),mean_post_cue_completion_tokens=('post_cue_completion_tokens','mean'),mean_post_cue_decisions=('post_cue_decisions','mean')).to_dict(orient='index'),limitations=['Directly attributed token usage is the request plus completion for flagged decisions, not incremental avoidable cost. Categories overlap.','Pairwise success strata are post-treatment descriptive subsets, not causal estimates.','Cue-conditioned comparison is observational and uses 2 task templates.','No additional paid inference, external side effects, or human-subject experiment.'])
(a.out/'followup_summary.json').write_text(json.dumps(res,indent=2))
print(json.dumps(res,indent=2))
