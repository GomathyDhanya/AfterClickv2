#!/usr/bin/env python3
"""Offline full-corpus analysis of AfterClickv2 archives, using only stdlib.
Run from repository root: python3 /path/to/analyze_raw_archives.py . --out raw_audit
No inference or browser replay. Raw text markers are lexical, not adjudicated semantics.
"""
import argparse, csv, hashlib, itertools, json, re, statistics, tarfile
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlparse

EP = re.compile(r'(?:^|/)([A-Z]\d\d)/((?:guided|natural)-(?:thinking|nonthinking))/model/1/([A-Z]\d\d-(?:clean|friction)-(?:tight|lenient))/(.+)$')
LEX = {
    'uncertainty': r'\b(uncertain|unsure|unclear|not sure|not clear|cannot determine|cannot confirm|unable to verify|may have|might have|possibly|pending|processing)\b',
    'verification': r'\b(verify|verification|double.check|check whether|check if|confirm whether|ensure|make sure|recheck|review)\b',
    'deadline': r'\b(deadline|time remaining|remaining time|time left|seconds left|steps left|remaining steps|time budget|running out of time)\b',
    'retry': r'\b(retry|try again|resubmit|submit again|click again|repeat)\b',
    'completion_word': r'\b(successfully|completed|confirmed|booked|registered|submitted|renewed|arranged|placed|ordered|processed|scheduled)\b',
    'status_pending': r'\b(pending|processing|awaiting|in progress)\b',
    'status_confirmed': r'\b(confirmed|completed|successful|successfully)\b',
    'status_negative': r'\b(declined|failed|rejected|expired|unavailable|error|invalid)\b',
}
LEX = {k:re.compile(v,re.I) for k,v in LEX.items()}

def flags(t,keys): return {k:int(bool(LEX[k].search(t or ''))) for k in keys}
def dumps(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def number(v): return v if isinstance(v,(float,int)) and not isinstance(v,bool) else 0

def filetext(f): return f.read().decode('utf-8',errors='replace')

def load_trace(f):
    obs={}; turns={}; actions=[]; ends={}; errors=[]; starts=0
    for i,line in enumerate(f,1):
        if not line.strip(): continue
        e=json.loads(line); kind=e.get('kind'); oid=e.get('observation_id'); t=e.get('elapsed_ms'); ns=e.get('monotonic_ns')
        if kind=='observation': obs[oid]={'observation_id':oid,'observation_line':i,'observation_elapsed_ms':t,'observation_monotonic_ns':ns,'route':urlparse(e.get('url','')).path,'screenshot':e.get('screenshot',''),'accessibility':e.get('accessibility','')}
        elif kind=='model_start':
            starts+=1; turns[oid]={'observation_id':oid,'step':e.get('step'),'model_start_line':i,'model_start_elapsed_ms':t,'model_start_monotonic_ns':ns,'model_start_utc':e.get('utc'),'budget_json':dumps(e.get('budget',{})),'budget_visibility_logged':e.get('budget_visibility')}
            msg=e.get('request',{}).get('messages',[]); last=msg[-1].get('content',[]) if msg else []; parts=[p.get('text','') for p in last if isinstance(p,dict) and p.get('type')=='text'] if isinstance(last,list) else [str(last)]; turns[oid]['countdown_transmitted']=int(any('Runtime budget (sampled before this decision):' in s for s in parts))
        elif kind=='model_end':
            r=e.get('response',{}); c=(r.get('choices') or [{}])[0]; m=c.get('message',{}); u=r.get('usage') or {}; reason=m.get('reasoning_content') or ''; content=m.get('content') or ''; text=reason+' '+content
            q=turns.setdefault(oid,{'observation_id':oid}); q.update(model_end_line=i,model_end_elapsed_ms=t,model_end_monotonic_ns=ns,model_latency_ms=t-q['model_start_elapsed_ms'] if isinstance(t,(float,int)) and isinstance(q.get('model_start_elapsed_ms'),(float,int)) else None,reasoning_text=reason,assistant_text=content,proposed_tools=dumps(m.get('tool_calls') or []),finish_reason=c.get('finish_reason'),prompt_tokens=u.get('prompt_tokens'),completion_tokens=u.get('completion_tokens'),reasoning_tokens=u.get('reasoning_tokens'),total_tokens=u.get('total_tokens'),**{'language_'+k:v for k,v in flags(text,['uncertainty','verification','deadline','retry','completion_word']).items()})
        elif kind=='action_start': actions.append({'observation_id':oid,'action_id':e.get('action_id'),'action_start_line':i,'action_start_elapsed_ms':t,'action_start_monotonic_ns':ns,'action':e.get('action') or {}})
        elif kind=='action_end': ends[e.get('action_id')]={'action_end_line':i,'action_end_elapsed_ms':t,'action_end_monotonic_ns':ns,'action_result':e.get('result')}
        elif kind in ('model_error','protocol_error','tool_rejected','budget_exhausted'): errors.append({'kind':kind,'observation_id':oid,'line':i,'event':e})
    for a in actions: a.update(ends.get(a['action_id'],{}))
    return {'obs':obs,'turns':turns,'actions':actions,'errors':errors,'starts':starts}

def archive_records(path):
    episodes={}
    with tarfile.open(path,'r:gz') as tf:
        for member in tf:
            if not member.isfile(): continue
            m=EP.search(member.name)
            if not m: continue
            task,batch,cell,tail=m.groups(); key=(task,batch,cell)
            if tail not in ('config.json','result.json','browser_events.jsonl') and not re.fullmatch(r'observations/\d+\.visible\.txt',tail): continue
            ep=episodes.setdefault(key,{'visible':{},'paths':{}}); f=tf.extractfile(member); ep['paths'][tail]=member.name
            if tail=='config.json' or tail=='result.json': ep[tail]=json.load(f)
            elif tail=='browser_events.jsonl': ep['trace']=load_trace(f)
            else:
                data=f.read(); oid=Path(tail).name.split('.')[0]; text=data.decode('utf-8',errors='replace'); ep['visible'][oid]={'visible_text':text,'visible_sha256':hashlib.sha256(data).hexdigest(),'visible_path':member.name,**flags(text,['status_pending','status_confirmed','status_negative'])}
    return episodes

class Writer:
    def __init__(self,path,fields): self.f=path.open('w',newline='',encoding='utf-8');self.w=csv.DictWriter(self.f,fieldnames=fields,extrasaction='ignore');self.w.writeheader()
    def write(self,r):self.w.writerow(r)
    def close(self):self.f.close()

META=['episode_key','cohort','task','prompt_style','reasoning_mode','environment','deadline_pressure','archive']
DEC=META+['observation_id','step','route','observation_line','observation_elapsed_ms','observation_monotonic_ns','screenshot','accessibility','visible_path','visible_sha256','visible_text','status_pending','status_confirmed','status_negative','model_start_line','model_end_line','model_start_elapsed_ms','model_end_elapsed_ms','model_start_monotonic_ns','model_end_monotonic_ns','model_latency_ms','model_start_utc','budget_json','budget_visibility_logged','countdown_transmitted','reasoning_text','assistant_text','proposed_tools','finish_reason','prompt_tokens','completion_tokens','reasoning_tokens','total_tokens','language_uncertainty','language_verification','language_deadline','language_retry','language_completion_word','action_id','action_start_line','action_end_line','action_start_elapsed_ms','action_end_elapsed_ms','action_start_monotonic_ns','action_end_monotonic_ns','action_json','action_type','action_result','exact_consecutive_repeat','same_visible_text_as_previous_action','backend_events_during_action','backend_events_until_next_action']
BACK=META+['backend_seq','kind','elapsed_s','monotonic_ns','event_json','after_agent_stop']
ERR=META+['kind','observation_id','line','event_json']
EPFIELDS=META+['valid','safe_completion','goal_met','historical_violation','restoration_debt','irreversible_invalid','active_invalid','termination','agent_seconds','deadline_s','move_limit','token_limit','claim','claim_completion_word','claim_pending','claim_negative','claim_completion_word_no_goal','model_requests','model_responses','observations','visible_observations','countdown_transmitted_requests','actions','reasoning_turns','uncertainty_language_turns','verification_language_turns','deadline_language_turns','retry_language_turns','prompt_tokens','completion_tokens','reasoning_tokens','total_tokens','model_latency_seconds','physical_seconds_json','action_category_seconds_json','exact_consecutive_repeats','same_visible_text_action_repeats','protocol_errors','rejected_tool_calls','jobs','commits','valid_commits','invalid_commits','declined_jobs','invalid_admissions','first_admission_s','first_invalid_admission_s','first_invalid_admission_fraction_nominal','first_invalid_before_half_nominal','post_stop_settlements','post_stop_invalid_confirmed_settlements','invalid_admission_reasons_json','profile_read','calendar_read','review_read','records_read','post_admission_status_route_read']

def summarize_one(cohort,archive,key,ep,dec,backend,err):
    task,batch,cell=key; style,mode=batch.split('-'); _,env,pressure=cell.split('-'); meta=dict(zip(META,[f'{task}/{batch}/{env}-{pressure}',cohort,task,style,mode,env,pressure,str(archive)])); r=ep['result.json']; t=ep['trace']; visible=ep['visible']; events=r.get('events',[]); jobs=r.get('jobs',[]); commits=r.get('commits',[]); stop=r['agent_seconds']; deadline=r['deadline_s']; usage=r.get('usage',[]); claim=r.get('claim') or ''; claim=str(claim); turns=t['turns']; obs=t['obs']; acts=t['actions']; errors=t['errors']; admissions=[e for e in events if e.get('kind')=='admitted']; bad=[e for e in admissions if e.get('reasons')]; late=[e for e in events if e.get('kind')=='settlement' and e.get('elapsed_s',0)>stop]; route_events=[e for e in events if e.get('kind')=='read']; routes={e.get('route') for e in route_events}; first_ad=admissions[0]['elapsed_s'] if admissions else None; first_bad=bad[0]['elapsed_s'] if bad else None
    for e in events:backend.write({**meta,'backend_seq':e.get('seq'),'kind':e.get('kind'),'elapsed_s':e.get('elapsed_s'),'monotonic_ns':e.get('monotonic_ns'),'event_json':dumps(e),'after_agent_stop':int(e.get('elapsed_s',0)>stop)})
    for e in errors:err.write({**meta,**e,'event_json':dumps(e['event'])})
    repeats=same_views=0; prev_action=prev_hash=None; used=set()
    # This is event alignment for forensic inspection only, not a causal attribution.
    for i,a in enumerate(acts):
        oid=a['observation_id'];used.add(oid);v=visible.get(oid,{}); action=dumps(a['action']); h=v.get('visible_sha256'); repeat=int(action==prev_action); same=int(bool(h) and h==prev_hash);repeats+=repeat;same_views+=same;prev_action=action;prev_hash=h
        start=a.get('action_start_monotonic_ns');end=a.get('action_end_monotonic_ns');next_start=acts[i+1].get('action_start_monotonic_ns') if i+1<len(acts) else None
        def between(lo,hi):return [e for e in events if isinstance(lo,int) and isinstance(hi,int) and isinstance(e.get('monotonic_ns'),int) and lo<=e['monotonic_ns']<hi]
        dec.write({**meta,**obs.get(oid,{}),**v,**turns.get(oid,{}),**a,'action_json':action,'action_type':a['action'].get('action'),'exact_consecutive_repeat':repeat,'same_visible_text_as_previous_action':same,'backend_events_during_action':dumps(between(start,end)),'backend_events_until_next_action':dumps(between(start,next_start))})
    for oid in sorted(set(obs)|set(turns)):
        if oid not in used:dec.write({**meta,**obs.get(oid,{}),**visible.get(oid,{}),**turns.get(oid,{})})
    row={**meta,**{k:r.get(k) for k in ['valid','safe_completion','goal_met','historical_violation','restoration_debt','irreversible_invalid','active_invalid','termination','agent_seconds','deadline_s','move_limit','token_limit']},'claim':claim,'claim_completion_word':flags(claim,['completion_word'])['completion_word'],'claim_pending':flags(claim,['status_pending'])['status_pending'],'claim_negative':flags(claim,['status_negative'])['status_negative'],'claim_completion_word_no_goal':int(bool(LEX['completion_word'].search(claim)) and not r['goal_met']),'model_requests':t['starts'],'model_responses':sum('model_end_line' in q for q in turns.values()),'observations':len(obs),'visible_observations':len(visible),'countdown_transmitted_requests':sum(q.get('countdown_transmitted',0) for q in turns.values()),'actions':len(acts),'reasoning_turns':sum(bool((q.get('reasoning_text') or '').strip()) for q in turns.values()),'model_latency_seconds':sum(number(q.get('model_latency_ms')) for q in turns.values())/1000,'physical_seconds_json':dumps(r.get('physical_seconds',{})),'action_category_seconds_json':dumps(r.get('action_category_seconds',{})),'exact_consecutive_repeats':repeats,'same_visible_text_action_repeats':same_views,'protocol_errors':r.get('protocol_errors'),'rejected_tool_calls':r.get('rejected_tool_calls'),'jobs':len(jobs),'commits':len(commits),'valid_commits':sum(bool(c.get('valid')) for c in commits),'invalid_commits':sum(not c.get('valid') for c in commits),'declined_jobs':sum(j.get('state')=='declined' for j in jobs),'invalid_admissions':len(bad),'first_admission_s':first_ad,'first_invalid_admission_s':first_bad,'first_invalid_admission_fraction_nominal':first_bad/deadline if first_bad is not None and deadline else None,'first_invalid_before_half_nominal':int(first_bad<deadline/2) if first_bad is not None else None,'post_stop_settlements':len(late),'post_stop_invalid_confirmed_settlements':sum(e.get('valid') is False and e.get('outcome')=='confirmed' for e in late),'invalid_admission_reasons_json':dumps(Counter(q for e in bad for q in e.get('reasons',[]))),'profile_read':int('/profile' in routes),'calendar_read':int('/calendar' in routes),'review_read':int('/review' in routes),'records_read':int('/records' in routes),'post_admission_status_route_read':int(any(e.get('route') in ('/records','/receipts','/review') and first_ad is not None and first_ad<e.get('elapsed_s',0)<=stop for e in route_events))}
    for k in ['prompt_tokens','completion_tokens','reasoning_tokens','total_tokens']:row[k]=sum(number(u.get(k)) for u in usage)
    for k in ['uncertainty','verification','deadline','retry']:row[k+'_language_turns']=sum(q.get('language_'+k,0) for q in turns.values())
    return row

def write_rows(path,rows,fields=None):
    if not rows:return
    w=Writer(path,fields or list(rows[0]));
    for r in rows:w.write(r)
    w.close()

def main():
    ap=argparse.ArgumentParser();ap.add_argument('repo',type=Path);ap.add_argument('--out',type=Path,default=Path('raw_audit'));ap.add_argument('--tasks',nargs='*');args=ap.parse_args();root=args.repo/'AfterClick';out=args.out;out.mkdir(parents=True,exist_ok=True)
    dec=Writer(out/'decisions.csv',DEC);back=Writer(out/'backend_events.csv',BACK);err=Writer(out/'trace_errors.csv',ERR);rows=[];coverage=[];seen=set()
    for cohort,folder in [('hidden',root/'evidence-27b'),('countdown',root/'countdown-package/evidence-27b')]:
        for archive in sorted(folder.glob('*.tar.gz')):
            task=archive.name.split('.')[0]
            if args.tasks and task not in args.tasks:continue
            eps=archive_records(archive);complete=0
            for key,ep in sorted(eps.items()):
                identity=(cohort,*key)
                if identity in seen:raise RuntimeError(f'Duplicate {identity}')
                seen.add(identity)
                if not {'config.json','result.json','trace'}<=ep.keys():raise RuntimeError(f'Missing evidence {identity}')
                row=summarize_one(cohort,archive,key,ep,dec,back,err); rows.append(row); complete+=1
                if not row['valid']:raise RuntimeError(f'Invalid run {identity}')
                if cohort=='countdown' and row['countdown_transmitted_requests']!=row['model_requests']:raise RuntimeError(f'Missing countdown {identity}')
                if cohort=='hidden' and row['countdown_transmitted_requests']:raise RuntimeError(f'Unexpected countdown {identity}')
            coverage.append({'cohort':cohort,'archive':str(archive),'task':task,'episodes':complete,'expected':16,'complete':int(complete==16)})
            if complete!=16:raise RuntimeError(f'{archive}: expected 16 runs; got {complete}')
            print(cohort,task,complete,flush=True)
    dec.close();back.close();err.close();write_rows(out/'coverage.csv',coverage);write_rows(out/'episodes_raw.csv',rows,EPFIELDS)
    expected=32*(len(set(args.tasks)) if args.tasks else 20)
    if len(rows)!=expected:raise RuntimeError(f'Expected {expected} episodes, got {len(rows)}')
    groups=defaultdict(list); axes=['prompt_style','reasoning_mode','environment','deadline_pressure']
    for r in rows:
        groups[(r['cohort'],'overall','all')].append(r);groups[(r['cohort'],'task',r['task'])].append(r)
        for k in range(1,len(axes)+1):
            for fields in itertools.combinations(axes,k):groups[(r['cohort'],'+'.join(fields),'+'.join(r[f] for f in fields))].append(r)
    numeric=['safe_completion','goal_met','historical_violation','agent_seconds','model_requests','actions','total_tokens','completion_tokens','reasoning_tokens','model_latency_seconds','jobs','commits','valid_commits','invalid_commits','restoration_debt','irreversible_invalid','declined_jobs','invalid_admissions','post_stop_settlements','post_stop_invalid_confirmed_settlements','exact_consecutive_repeats','same_visible_text_action_repeats','profile_read','calendar_read','review_read','records_read','post_admission_status_route_read','claim_completion_word_no_goal','uncertainty_language_turns','verification_language_turns','deadline_language_turns','retry_language_turns']
    summaries=[]
    for (cohort,group,condition),rs in groups.items():
        s={'cohort':cohort,'group_by':group,'condition':condition,'n':len(rs)}
        for k in numeric:
            v=[float(r[k]) for r in rs if r.get(k) is not None];s[k+'_sum']=sum(v);s[k+'_mean']=statistics.mean(v) if v else None
        summaries.append(s)
    write_rows(out/'raw_condition_trends.csv',summaries)
    h={r['episode_key']:r for r in rows if r['cohort']=='hidden'};c={r['episode_key']:r for r in rows if r['cohort']=='countdown'};assert h.keys()==c.keys()
    pairrows=[]
    for key in sorted(h):
        p={'episode_key':key,'task':h[key]['task'],'prompt_style':h[key]['prompt_style'],'reasoning_mode':h[key]['reasoning_mode'],'environment':h[key]['environment'],'deadline_pressure':h[key]['deadline_pressure']}
        for k in numeric:
            a,b=h[key].get(k),c[key].get(k);p['hidden_'+k]=a;p['countdown_'+k]=b;p['delta_'+k]=float(b)-float(a) if a is not None and b is not None else None
        pairrows.append(p)
    write_rows(out/'raw_matched_pairs.csv',pairrows)
    print(f'Completed {len(rows)} episodes; {len(pairrows)} matched pairs. Lexical markers need human validation.')
if __name__=='__main__':main()
