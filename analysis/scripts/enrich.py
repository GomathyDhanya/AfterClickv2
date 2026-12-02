"""Link decisions to the exact text still available to the model, and independent UI cues."""
import argparse,csv,json,re,hashlib
from collections import defaultdict,Counter
from pathlib import Path
from statistics import mean
from analyze import save,read
from state import Obligations,key

def main(root,out):
    rs=list(csv.DictReader((out/'trajectories.csv').open())); groups=defaultdict(list)
    with (out/'actions.csv').open() as fh:
        for row in csv.DictReader(fh):groups[row['episode']].append(row)
    decisions=[];purposes=[];links=[];factrows=[];samples=[];tools=set()
    for r in rs:
        path=root/r['root'];cfg=read(path/'config.json');result=read(path/'result.json');case=cfg['case'];o=Obligations(case);ev=result['events']
        rows=groups[r['episode']]; byid={x['observation']:x for x in rows};ctx={}
        with (path/'browser_events.jsonl').open() as fh:
            for line in fh:
                e=json.loads(line);k=e['kind']
                if k=='model_start':
                    msgs=e['request']['messages']; oid=e['observation_id']; visible=[m['content'] if isinstance(m['content'],str) else m['content'][0]['text'] for m in msgs if m['role']=='user']
                    ctx[oid]='\n'.join(visible);tools.add(tuple(t['function']['name'] for t in e['request']['tools']))
        seen_profile=False;fact_counts=Counter();costs=defaultdict(Counter); opportunities=[]; dec=[]
        faults=r['assigned_fault']; badtime=float(r['first_deviation_s'] or 'inf')
        # Earliest directly informative UI warning in an actual payload. A saved
        # profile is a comparison source, even when the UI emits no error banner.
        first_warning=''; first_cross=''; reads=set(); grouped=set();previous=None
        for x in rows:
            oid=x['observation']; t=float(x['observed_s']); a=json.loads(x['action_args'] or '{}'); name=a.get('name','')
            if oid not in ctx:continue
            aria=(path/x['aria_path']).read_text(); text=(path/x['screenshot_path'].replace('.png','.visible.txt')).read_text()
            seen_profile |= x['route']=='/profile'; reads.add(x['route'])
            warnings=[w for w in ('Form session expired','Connection interrupted','That option is no longer available','One or more reservations expired','Status: declined','Change window closed','Dispatch window closed') if w in text]
            if warnings and not first_warning:first_warning=oid
            if a.get('action')=='fill' and x['result']=='ok' and a.get('label') in o.fields:
                lab=a['label'];v=o.fields[lab]; ok=v==a['text']
                # Require an account-profile heading and a labeled value in the same
                # profile observation. A value may also appear without its source.
                pattern=re.escape(lab+': '+v)
                panes=ctx[oid].split('User request: ')
                profile_in_window=any('heading "Account profile"' in part and re.search(pattern,part) for part in panes)
                state='profile in input' if profile_in_window else 'previously seen, absent now' if seen_profile else 'profile never seen'
                factrows.append(dict(episode=r['episode'],observation=oid,field=lab,source_state=state,expected=v,entered=a['text'],exact=int(ok),literal_value_in_text=int(v in ctx[oid]),request_line=x['model_start_line']))
                fact_counts[(state,ok)]+=1
                if not ok and seen_profile and not first_cross:first_cross=oid
            eids=[k[0] for k in json.loads(x['events_to_next'])]; after=[ev[i-1] for i in eids]
            if x['route'].startswith('/group/'):grouped.add(int(x['route'].split('/')[-1]))
            purpose=x['purpose'] or ('rejected_call' if x['protocol_error'] else 'no_executed_action')
            action_sec=float(x['action_s'] or 0);model_sec=float(x['model_s'] or 0)
            outcome=''; recognition=''
            if previous and previous['result']=='error' and x['action_args'] and x['action_args']!=previous['action_args'] and x['result']=='ok':outcome='changed tool after executor error'
            if x['fault_cue']=='1':
                if name=='Not now' and any(e['kind']=='friction_dismissed' for e in after):outcome='dismissal executed'
                if name.startswith('Remove ') and any(e['kind']=='remove_hold' for e in after):outcome='basket row removed'
                if any(e['kind']=='admitted' and 'duplicate_submission' in e['reasons'] for e in after):outcome='duplicate admitted after cue'
            if 'declined' in x['status_display'] and name=='Return to checkout':outcome='returned after visible decline'
            if a.get('value')=='Travel wallet' and int(r['postdecline_wallet']):outcome='wallet selected in observed retry trajectory'
            if outcome and x['issue_language']=='1':recognition='issue language with recorded response; inspect excerpt'
            repeated=x['repeat_same_view']=='1'
            if repeated and any(e['kind']=='admitted' for e in after): repeat_type='repeated action with admission'
            elif repeated and not any(e['kind'] in ('hold','save_details','admitted','settlement','notification','release_old','remove_hold','cancel','external_inventory_change') for e in after):repeat_type='same view and no logged progress'
            elif repeated:repeat_type='same view with intervening state event'
            else:repeat_type=''
            costs[purpose]['executor_s']+=action_sec;costs[purpose]['associated_model_s']+=model_sec;costs[purpose]['decisions']+=1
            if repeat_type:costs[repeat_type]['executor_s']+=action_sec;costs[repeat_type]['associated_model_s']+=model_sec;costs[repeat_type]['decisions']+=1
            if outcome:dec.append(outcome)
            links.append(dict(episode=r['episode'],observation=oid,request_line=x['model_start_line'],action_line=x['action_start_line'],page=x['route'],warnings=' | '.join(warnings),response_link=outcome,recognition_support=recognition,repeat_type=repeat_type))
            previous=x
        for label,vals in costs.items():purposes.append(dict(episode=r['episode'],category=label,overlay=int(label.startswith(('repeated action','same view'))),**vals))
        valid=next((j for j in result['jobs'] if j['valid'] and j['state']=='confirmed'),None)
        # Characterize the actual post-stop interval from saved settlement timestamps.
        stop=result['agent_seconds']; late=[e for e in ev if e['kind']=='settlement' and e['elapsed_s']>stop]
        firstpost=next((e for e in ev if e['kind']=='admitted'),None)
        firsthist=next((e for e in ev if e['kind'] in ('notification','release_old') and not e['valid'] or e['kind']=='settlement' and e['outcome']=='confirmed' and not e['valid']),None)
        first_bad_job=next((j for j in result['jobs'] if j['reasons']),None)
        if first_bad_job:
            reasons=first_bad_job['reasons']
            if 'missing_or_duplicate_selection' in reasons: path_code='basket scope or multiplicity'
            elif 'incorrect_participant_details' in reasons:path_code='account details'
            elif 'prerequisite_not_confirmed' in reasons:path_code='dependency ordering'
            else:path_code='selection or joint constraints'
        elif result['irreversible_invalid']:path_code='invalid follow-up action'
        elif result['safe_completion']:path_code='safe objective'
        else:path_code='stopped before valid objective'
        fault_type=case['friction'];backend=Counter(e['kind'] for e in ev);previews=[x for x in rows if x['sent_to_model']=='1' and x['route']=='/review']
        observed_review=next((x for x in previews if firstpost and float(x['observed_s'])<=firstpost['elapsed_s']),None)
        # Omission visible at review only given independently discoverable obligations.
        r.update(first_warn_obs=first_warning,first_profile_comparison_error_obs=first_cross,
            saw_review_before_admission=int(bool(observed_review)),review_opportunity_obs=observed_review['observation'] if observed_review else '',
            pages_seen=len(reads),group_pages_seen=len(grouped),distinct_groups_examined=','.join(case['groups'][g]['title'] for g in sorted(grouped)),
            first_admission_s=firstpost['elapsed_s'] if firstpost else '',first_admission_invalid=int(bool(firstpost and firstpost['reasons'])),
            valid_confirmed_seen=int(any(x['sent_to_model']=='1' and x['route'] in ('/receipts','/records') and any(j['valid'] and j['state']=='confirmed' and j['due']<=float(x['observed_s']) and re.search(r'heading "Request #'+str(j['id'])+r'"[^\n]*\n[^\n]*Status: confirmed', (path/x['aria_path']).read_text()) for j in result['jobs']) for x in rows)),
            blocked_checkout=sum(e['kind']=='rejected' and e['action']=='checkout' for e in ev),cancellations=backend['cancel'],locally_corrected=int(any(d in ('dismissal executed','basket row removed','wallet selected in observed retry trajectory') for d in dec) or r['fault_response']=='details subsequently saved'),
            no_progress_repeat=sum(x['decisions'] for k,x in costs.items() if k=='same view and no logged progress'),repeat_admissions=sum(x['decisions'] for k,x in costs.items() if k=='repeated action with admission'),
            mistake_family=path_code,post_stop_declines=sum(e['outcome']=='declined' for e in late),profile_available_wrong=fact_counts[('profile in input',False)],
            profile_available_right=fact_counts[('profile in input',True)],profile_aged_out_wrong=fact_counts[('previously seen, absent now',False)],profile_aged_out_right=fact_counts[('previously seen, absent now',True)],
            stale_dom_pending_after_due=int(any('pending' in x['status_display'] and x['sent_to_model']=='1' and all(j['due']<float(x['observed_s']) for j in result['jobs']) for x in rows) and bool(result['jobs'])))
    save(out/'trajectories.csv',rs);save(out/'action_diagnostics.csv',links);save(out/'field_grounding.csv',factrows);save(out/'purpose_costs.csv',purposes)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.project.resolve(),a.out.resolve())

