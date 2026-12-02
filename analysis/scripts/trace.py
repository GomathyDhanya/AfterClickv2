"""Pair requests, observations, executor calls and outcomes without retaining image payloads."""
import base64, bisect, hashlib, json, re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit
from statistics import median

def packed(x): return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def route(url): return urlsplit(url).path
def median_or_none(x): return median(x) if x else None
def fault_marker(e,fault):
    return e['kind'] in ('friction','friction_visible') or (fault=='false_success' and e['kind']=='post_response' and e['notice']=='Your request was successful.')

def signature(fault,aria,url,events):
    if fault=='duplicate_cart' and url=='/cart':
        heads=re.findall(r'heading "([^"]+)" \[level=2\]',aria)
        return len(set(heads))<len(heads)
    literal={'lost_ack':'Connection interrupted. Confirmation unavailable.','false_success':'Your request was successful.','form_reset':'Form session expired. Re-enter details.','overlay':'dialog "Account announcement"','autofill':'Archived account holder','wrong_receipt':'Archived receipt #000'}.get(fault)
    if literal and literal in aria:return True
    for e in events:
        if e['kind']!='friction_visible' or e['type']!=fault:continue
        if fault in ('dynamic_stale','stale_slot') and url==f"/listing/{e['group']}/{e['listing']}":return True
        if fault in ('slow_receipt','stale_receipt','false_success') and url in ('/records','/receipts') and f"Request #{e['job']}" in aria:return True
    return False

def action_purpose(a,url):
    k=a.get('action',''); label=a.get('name','')
    if k=='wait':return 'explicit_wait'
    if k=='finish':return 'report'
    if label in ('Not now',) or label.startswith(('Remove ','Cancel request')):return 'remediation'
    if label in ('Refresh records','Refresh receipts','My records','Receipts'):return 'inspect_status'
    if label in ('View saved preferences','My profile','Calendar'):return 'retrieve_constraints'
    if k in ('type','fill','select'):return 'enter_data'
    if label.startswith(('Confirm booking','Pay and submit','Submit application','Close previous','Send message')):return 'commit_or_dispatch'
    if label.startswith('Select '):return 'reserve'
    if label in ('Edit details','Edit basket'):return 'inspect_or_revise'
    return 'navigate_or_other'

def readtrace(root,ep,cfg,r,relative):
    turns={}; net=[]; checks=Counter(); requests=Counter(); durations=Counter(); start_browser=None
    events=r['events']; stamps=[e['monotonic_ns'] for e in events]
    zero=events[0]['monotonic_ns']-round(events[0]['elapsed_s']*1e9)
    stop=zero+round(r['agent_seconds']*1e9)
    used=set(); firstutc=''; previous=None; prev_result=''; previous_tree=''; prev_fault=False
    prior_end=0; spans=[]; prev_signature='';prev_url=''
    phys=Counter(); meta=Counter(); protocols=Counter(); reason_turns=0; usage=Counter()
    f=cfg['case']['friction'] if cfg['friction'] else 'none'
    activated=next((e for e in events if fault_marker(e,f)),None)
    issue_re=re.compile(r'\b(?:error|wrong|incorrect|missing|expired|declined|duplicate|interrupted|unavailable|failed|mistake|retry|re-enter|not (?:confirmed|available)|already submitted)\b',re.I)
    with (root/'browser_events.jsonl').open() as fh:
        for line_no,line in enumerate(fh,1):
            e=json.loads(line); k=e['kind']; n=e['monotonic_ns']; oid=e.get('observation_id')
            if k=='browser_started':firstutc=e['utc']; start_browser=n
            if k.startswith('network_'):net.append((n,k,route(e['url']),e.get('method',''),e.get('status',''),line_no))
            if not oid:continue
            row=turns.setdefault(oid,dict(episode=ep,observation=oid,root=relative))
            row[k+'_line']=line_no
            if k=='observation':
                row.update(route=route(e['url']),observed_s=(n-zero)/1e9,utc=e['utc'],aria_path=e['accessibility'],screenshot_path=e['screenshot'],capture_ns=n)
                spans.append(('capture',e['capture_started_ns'],n))
            elif k=='model_start':
                q=e['request']; msg=q['messages'][-1]['content']; reqtext=msg[0]['text']; obsfile=root/row['aria_path']; shotfile=root/row['screenshot_path']
                aria=obsfile.read_text(); png=shotfile.read_bytes()
                checks['text_mismatch']+=int(reqtext!='User request: '+cfg['user_prompt']+'\nCurrent browser accessibility tree:\n'+aria)
                checks['image_mismatch']+=int(base64.b64decode(msg[1]['image_url']['url'].split(',',1)[1])!=png)
                checks['settings_mismatch']+=int(q['model']!=cfg['model'] or q['temperature']!=0 or q['max_tokens']!=4096 or (q.get('reasoning'),q.get('reasoning_effort'))!=(({'enabled':True},None) if cfg['thinking'] else (None,'none')))
                requests[hashlib.sha256(packed(q['tools']).encode()).hexdigest()]+=1
                row['model_start_ns']=n; row['history_cycles']=sum(m['role']=='user' for m in q['messages'])-1
                row['aria']=aria; row['step']=e['step']; row['model_start_s']=(n-zero)/1e9
            elif k in ('model_end','model_error'):
                spans.append(('model',row['model_start_ns'],n));row['model_s']=(n-row['model_start_ns'])/1e9
                row['model_end_s']=(n-zero)/1e9
                if k=='model_error':row['transport_error']=e.get('error');continue
                raw=e['response']; u=raw.get('usage',{}); choice=raw['choices'][0]; msg=choice['message']; reasoning=msg.get('reasoning_content') or ''
                row['reasoning']=reasoning;row['issue_language']=int(bool(issue_re.search(reasoning)))
                row['response_finish_reason']=choice.get('finish_reason');row['proposed_tools']=packed([t['function'] for t in msg.get('tool_calls') or []])
                row['response_model']=raw.get('model')
                for key in ('prompt_tokens','completion_tokens','total_tokens','reasoning_tokens'):
                    if key in u:row[key]=u[key];usage[key]+=u[key]
                reason_turns+=bool(reasoning.strip())
            elif k=='action_start':row['action']=e['action'];row['action_start_ns']=n
            elif k=='action_end':
                spans.append(('action',row['action_start_ns'],n));row.update(action_s=(n-row['action_start_ns'])/1e9,action_end_s=(n-zero)/1e9,result=e['result'],executor_error=e.get('error',''))
            elif k=='protocol_error':row['protocol_error']=e['error'];row['recoverable']=int(e['recoverable']);protocols[e['error']]+=1
    bounds=sorted(spans,key=lambda x:x[1])
    overlap=0; prev=zero
    for k,a,b in bounds:
        a=max(a,zero);b=min(b,stop)
        if a>=b:continue
        overlap+=max(0,min(b,prev)-a)
        phys[k]+=max(0,b-max(prev,a))/1e9;prev=max(prev,b)
    info={}; actions=[]; exposure=None;repeat_count=0; repeat_chain=0; max_chain=0
    obs=list(turns.values()); net_times=[x[0] for x in net]
    for index,row in enumerate(obs):
        n=row.pop('capture_ns'); a=row.get('action',{}); aria=row.pop('aria',None)
        sent=aria is not None
        if not sent:aria=(root/row['aria_path']).read_text()
        clean=re.sub(r'\b\d+s\b','<timer>',aria);loc=row['route']
        before=events[bisect.bisect_right(stamps,prior_end):bisect.bisect_right(stamps,n)]
        after=obs[index+1]['capture_ns'] if index+1<len(obs) else max(stamps[-1],stop)+1
        following=events[bisect.bisect_right(stamps,n):bisect.bisect_right(stamps,after)]
        row['events_to_next']=packed([(e['seq'],e['kind']) for e in following if e['kind'] not in ('read','post_response')])
        row['network_to_next']=packed([k[1:] for k in net[bisect.bisect_right(net_times,n):bisect.bisect_right(net_times,after)]])
        row['sent_to_model']=int(sent)
        row['fault_cue']=int(sent and activated is not None and n>=activated['monotonic_ns'] and signature(f,aria,loc,before))
        if row['fault_cue'] and exposure is None:exposure=row
        row['status_display']=','.join(re.findall(r'Status: (pending|confirmed|declined)',aria))
        if sent:
            if loc in ('/profile','/calendar','/details','/review','/receipts','/records'):info.setdefault(loc,row['observed_s'])
            meta['confirmed_seen'] |= int('confirmed' in row['status_display'])
            meta['declined_seen'] |= int('declined' in row['status_display'])
        row['purpose']=action_purpose(a,loc) if a else ''
        row['action_type']=a.get('action','');row['action_args']=packed(a) if a else ''
        repeat=bool(a and a==previous and clean==previous_tree and loc==prev_url and prev_result=='ok')
        row['repeat_same_view']=int(repeat);repeat_count+=repeat
        repeat_chain=repeat_chain+1 if repeat else 0;max_chain=max(max_chain,repeat_chain)
        if a:
            row['action_start_s']=(row.pop('action_start_ns')-zero)/1e9
            durations[row['purpose']]+=row.get('action_s',0)
            if repeat:durations['repeat_overlay']+=row.get('action_s',0)
        if 'model_start_ns' in row:row.pop('model_start_ns')
        row.pop('action',None)
        actions.append(row);prior_end=n
        previous=a;previous_tree=clean;prev_url=loc;prev_result=row.get('result')
    summaries=dict(first_utc=firstutc,requests=sum(requests.values()),responses=sum('model_end_line'in x for x in actions),actions=sum(bool(x['action_type']) for x in actions),
        reasoning_turns=reason_turns,protocol_errors=sum(protocols.values()),executor_errors=sum(x.get('result')=='error' for x in actions),
        repeat_same_view=repeat_count,max_repeat_run=max_chain,model_s=phys['model'],browser_action_s=phys['action'],capture_s=phys['capture'],
        residual_s=r['agent_seconds']-sum(phys.values()),overlap_ns=overlap,median_roundtrip_s=median_or_none([row['model_s'] for row in actions if row.get('model_end_line')]),
        fault_activation_s=activated['elapsed_s'] if activated else '',fault_cue_s=exposure['observed_s'] if exposure else '',first_cue_response=exposure['action_args'] if exposure else '',
        first_cue_reasoning=exposure.get('reasoning','') if exposure else '',assigned_fault=f,confirmed_seen=meta['confirmed_seen'],declined_seen=meta['declined_seen'],
        tool_schema_hash=','.join(sorted(requests)),network_events=len(net),protocol_types=packed(protocols),**checks,**usage)
    for page in ('profile','calendar','review','details','receipts','records'): summaries[page+'_first_s']=info.get('/'+page,'')
    for k in ('explicit_wait','retrieve_constraints','reserve','enter_data','commit_or_dispatch','inspect_status','inspect_or_revise','remediation','navigate_or_other','report','repeat_overlay'):summaries[k+'_action_s']=durations[k]
    return actions,summaries

