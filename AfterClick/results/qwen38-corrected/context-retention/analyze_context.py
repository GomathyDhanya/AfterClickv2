"""Recorded logical prompt audit; exact-value presence, not neural memory."""
import gzip, hashlib, json, re, sys, unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse
import numpy as np
import pandas as pd
D=Path(__file__).resolve().parent
ROOT=D/'cache'
from catalog_snapshot import BY_ID
assert hashlib.sha256((D/'catalog_snapshot.py').read_bytes()).hexdigest()=='a31cfe61ec0885423c7355f1f388b392dcfee94f7c2778c564b9bc3888af1533'
M=json.loads((ROOT/'manifest.json').read_text())
FAULT=json.loads((D/'fault_mapping.json').read_text())
PROFILE_ONLY='--profile' in sys.argv
OUT=D/('profile_output' if PROFILE_ONLY else 'output');OUT.mkdir(exist_ok=True)
dec=defaultdict(dict)
with gzip.open(ROOT/'decisions.jsonl.gz','rt') as f:
 for l in f:
  r=json.loads(l);dec[r['episode']][r['request_line']]=r
assert len(dec)==640 and sum(map(len,dec.values()))==16480
assert hashlib.sha256(gzip.open(ROOT/'decisions.jsonl.gz','rb').read()).hexdigest()==M['decisions_sha256']
def norm(s):
 return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(s)).casefold()).strip()
def matcher(s):
 return re.compile(r'(?<![\w@.-])'+re.escape(norm(s))+r'(?![\w@-])')
# Avoid generic terms and short numbers; exclude labels with semantically broad values, 
# retain task-specific names, emails, identifiers, dates, addresses and affiliations.
EXCLUDE={'Party size','Attendees','Guest count','Claim amount','Research area','Department','Meeting title','Room'}
facts={}
for task,c in BY_ID.items():
 entries={k:v for k,v,_ in c.fields if k not in EXCLUDE}
 if c.notify:entries['Notification recipient']=c.notify
 facts[task]={'Verbatim saved profile':c.profile} if PROFILE_ONLY else entries
pd.DataFrame([{'task':t,'fact':k,'value':v} for t,fs in facts.items() for k,v in fs.items()]).to_csv(OUT/'fact_dictionary.csv',index=False)
rows=[]; episodes=[]; entry=[]; traces=[]; seq={}
for ep in sorted(dec):
 p=ROOT/'requests'/ep/'requests.json.gz'
 if not p.exists():raise FileNotFoundError(f'Missing request trace: {ep}; run collect_requests.py')
 loaded=json.load(gzip.open(p,'rt')); requests=loaded['rows']
 task,config,_,vis,_,name=ep.split('/')
 style,mode=config.split('-');env,deadline=name.split('-')[1:]
 fric=env=='friction'
 meta=dict(episode=ep,task=task,fault=FAULT[task],style=style,thinking=mode,visibility=vis,deadline=deadline,environment=env)
 raw=json.load(open(ROOT/'raw'/ep/'result.json'))
 events=[e for e in raw['events'] if e['kind'] in ['friction','friction_visible']]
 exposure_ns=min((e['monotonic_ns'] for e in events),default=None)
 exposure=next((i for i,q in enumerate(requests) if exposure_ns is not None and q['monotonic_ns']>=exposure_ns),None)
 fs=facts[task];patterns={k:matcher(v) for k,v in fs.items()}
 seen=set(); prev_present=set();ever_lost=set();ever_reacquired=set();curr=[]
 seeded=set(); last_source={}
 for i,q in enumerate(requests):
  assert q['line'] in dec[ep] and q['obs']==dec[ep][q['line']]['observation_id']
  msgs=q['messages']
  latest=[m for m in msgs if m['role']=='user'][-1]['content']
  assert 'Current browser accessibility tree:' in latest,(ep,i)
  prompt,tree=latest.split('Current browser accessibility tree:',1)
  tree=tree.split('Runtime budget (sampled before this decision):',1)[0]
  norm_prompt,norm_tree=norm(prompt),norm(tree)
  # Content of retained logical messages and tool-call arguments, excluding tool names,
  # metadata, response-only reasoning and screenshots. All historic user messages are text.
  chunks=[]
  for m in msgs:
   chunks.append(m['content'])
   for a in m.get('tool_calls') or []:
    chunks.append(a.get('function',{}).get('arguments',''))
  text=norm(' '.join(chunks))
  here={k for k,p in patterns.items() if p.search(norm_tree)}
  inst={k for k,p in patterns.items() if p.search(norm_prompt)}
  if i==0:seeded=inst.copy()
  present={k for k,p in patterns.items() if p.search(text)}
  prior=seen.copy()
  # grounded by earlier user instruction or browser ARIA; don't count assistant invention as exposure
  at_risk=prior&prev_present
  losses=at_risk-present
  reappear=(prior-prev_present)&here
  ever_lost.update(losses);ever_reacquired.update(reappear & ever_lost)
  ages={k:i-last_source[k] for k in last_source}
  seen.update(here|inst)
  for k in here|inst:last_source[k]=i
  d=dec[ep][q['line']];a=d['action'] or {}
  if not isinstance(a,dict):a={}
  route=urlparse(q['url'] or '').path
  curr.append(dict(step=i,obs=q['obs'],line=q['line'],route=route,seen=seen.copy(),prior=prior,present=present,here=here,losses=losses,reappear=reappear,at_risk=at_risk,seeded=seeded))
  for k in fs:
   rows.append(meta|dict(step=i,obs=q['obs'],request_line=q['line'],route=route,exposure_step=exposure,fact=k,history_user_turns=sum(m['role']=='user' for m in msgs)-1,last_source_age=ages.get(k),seeded=int(k in seeded),seen_before=int(k in prior),seen_through_turn=int(k in seen),present=int(k in present),current_tree=int(k in here),at_risk=int(k in at_risk),lost=int(k in losses),reacquired=int(k in reappear),action=a.get('action'),action_label=a.get('label',a.get('name',''))))
  if a.get('action')=='fill':
   label=a.get('label','');k='Notification recipient' if label=='Recipient' else label
   if k in fs:
    av=a.get('text',''); correct=norm(av)==norm(fs[k])
    entry.append(meta|dict(step=i,obs=q['obs'],request_line=q['line'],route=route,exposure_step=exposure,fact=k,expected=fs[k],actual=av,last_source_age=ages.get(k),correct=int(correct),seen_before=int(k in prior),present=int(k in present),current_tree=int(k in here),seeded=int(k in seeded)))
  prev_present=present
 episodes.append(meta|dict(safe=int(raw['safe_completion']),n_requests=len(curr),exposure_step=exposure,exposed=int(exposure is not None),exposure_events=len(events),facts=len(fs),seeded=len(seeded),observed_any=len(seen),distinct_lost=len(ever_lost),distinct_reacquired=len(ever_reacquired),any_loss=int(bool(ever_lost)),risk_transitions=sum(len(q['at_risk']) for q in curr),loss_transitions=sum(len(q['losses']) for q in curr),source_seen_opportunities=sum(len(q['prior']) for q in curr),absent_seen_opportunities=sum(len(q['prior']-q['present']) for q in curr),reacquisition_transitions=sum(len(q['reappear']) for q in curr)))
 traces.append(dict(episode=ep,trace_sha256=loaded['trace_sha256'],raw_bytes=loaded['raw_bytes'],requests=len(curr)))
 seq[ep]=curr
# Matched exposure window anchored to first recorded cue in friction, clean at same ordinal step.
# Both trajectories must have shared grounded facts present at the preceding turn and
# complete post windows. For transparency compute four horizons.
pairrows=[]; pair_status=[]
for ep,fr in seq.items():
 if '-friction-' not in ep:continue
 ctl=ep.replace('-friction-','-clean-')
 if ctl not in seq:continue
 e=next(x for x in episodes if x['episode']==ep)
 k=e['exposure_step'];c=seq[ctl]
 for horizon in [1,3,5,8]:
  eligible=True;why='eligible'
  if k is None:eligible=False;why='no_recorded_cue'
  elif k==0:eligible=False;why='no_pre_turn'
  elif min(len(fr),len(c))<k+horizon:eligible=False;why='insufficient_matched_followup'
  else:
   f0=fr[k-1];c0=c[k-1];common=f0['seen']&c0['seen']&f0['present']&c0['present']
   if not common:eligible=False;why='no_common_observed_present_facts'
  pair_status.append({v:e[v] for v in ['episode','task','fault','style','thinking','visibility','deadline']}|dict(horizon=horizon,anchor=k,eligible=int(eligible),reason=why))
  if not eligible:continue
  for fact in sorted(common):
   for en,trace in [('clean',c),('friction',fr)]:
    window=trace[k:k+horizon]
    pairrows.append({v:e[v] for v in ['episode','task','fault','style','thinking','visibility','deadline']}|dict(match_episode=ctl if en=='clean' else ep,environment=en,anchor=k,horizon=horizon,fact=fact,seeded=int(fact in trace[0]['seeded']),absent_any=int(any(fact not in q['present'] for q in window)),absent_end=int(fact not in window[-1]['present']),lost_and_reacquired=int(any(fact not in q['present'] and any(fact in z['here'] for z in window[j+1:]) for j,q in enumerate(window))),browser_revisit=int(any(fact in q['here'] for q in window))))
# Explicit context snapshot before initial recipient fill, not send (incorrect value may already be in form).
rdf=pd.DataFrame(rows);edf=pd.DataFrame(episodes);ddf=pd.DataFrame(entry);pr=pd.DataFrame(pairrows);ps=pd.DataFrame(pair_status)
for name,df in [('fact_turns.csv.gz',rdf),('episode_retention.csv',edf),('field_entries.csv',ddf),('exposure_fact_pairs.csv',pr),('exposure_eligibility.csv',ps),('trace_hashes.csv',pd.DataFrame(traces))]:df.to_csv(OUT/name,index=False)
def group(df,keys,cols):
 return df.groupby(keys,dropna=False)[cols].sum().reset_index()
print('coverage',len(edf),edf.n_requests.sum(),len(rdf),'entries',len(ddf))
print('fact_count',sum(len(v) for v in facts.values()))
print('episode totals')
print(edf.groupby(['style','environment']).agg(episodes=('episode','size'),n_requests=('n_requests','sum'),any_loss=('any_loss','sum'),distinct_lost=('distinct_lost','sum'),distinct_reacquired=('distinct_reacquired','sum'),risk_transitions=('risk_transitions','sum'),loss_transitions=('loss_transitions','sum'),source_seen_opportunities=('source_seen_opportunities','sum'),absent_seen_opportunities=('absent_seen_opportunities','sum')).to_string())
print('\nwindow eligibility\n',ps.groupby(['horizon','reason']).size())
print('\nwindow results\n',pr.groupby(['horizon','style','environment']).agg(facts=('fact','size'),pairs=('episode','nunique'),absent_any=('absent_any','sum'),absent_end=('absent_end','sum'),reacquired=('lost_and_reacquired','sum')).to_string())
if ddf.empty:sys.exit(0)
first=ddf.sort_values('step').drop_duplicates(['episode','fact'])
print('\nfirst recipient fills\n',first[first.fact=='Notification recipient'].groupby(['style','environment','seen_before','present','correct']).size().to_string())
print('\nfirst all fields\n',first.groupby(['style','environment','seen_before','present','correct']).size().to_string())
