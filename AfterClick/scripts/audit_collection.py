"""Join public decisions, model latency, and private effects using the monotonic clock."""
import argparse,csv,itertools,json,statistics
from collections import Counter,defaultdict
from pathlib import Path

def emit(path,rows):
    if not rows:return
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)

def main(root):
    traces=[]; decisions=[];effects=[];exceptions=[]
    for p in sorted(root.glob('model/*/*/*/*/*/config.json')):
        folder=p.parent
        if not (folder/'result.json').exists():continue
        config=json.loads(p.read_text());result=json.loads((folder/'result.json').read_text())
        ident=str(folder.relative_to(root)); events=result['events']
        timeline=[]
        with (folder/'browser_events.jsonl').open() as f:
            for line in f:
                row=json.loads(line)
                if row['kind']=='model_start':row.pop('request',None)
                timeline.append(row)
        obs={r['observation_id']:r for r in timeline if r['kind']=='observation'}
        ends={r['action_id']:r for r in timeline if r['kind']=='action_end'}
        calls={r['observation_id']:r for r in timeline if r['kind']=='model_start'}
        replies={r['observation_id']:r for r in timeline if r['kind']=='model_end'}
        actions=[r for r in timeline if r['kind']=='action_start']
        shot_count=0
        for k in obs:
            artifacts=[folder/'observations'/(k+suffix) for suffix in ('.png','.txt','.visible.txt')]
            if all(f.is_file() and f.stat().st_size for f in artifacts):shot_count+=1
            else:exceptions.append((ident,k,'missing observation artifact'))
        at_pay=next((e['time'] for e in events if e['action']=='pay' and e['effect']=='accepted'),None)
        at_b=next((e['time'] for e in events if e['action']=='reserve'),None)
        checks_before_expiry=0; waits_before_b=0;latencies=[]
        counted=[]
        for i,a in enumerate(actions):
            k=a['observation_id']; end=ends.get(a['action_id']);o=obs[k]
            if end is None or k not in calls or k not in replies:
                exceptions.append((ident,k,'missing action or inference boundary'));continue
            pub=(folder/'observations'/(k+'.txt')).read_text()
            before=a['monotonic_ns']/1e9
            after=end['monotonic_ns']/1e9
            # Some mouse and key operations dispatch an HTTP request asynchronously.
            # Associate ambiguous late requests by the latest preceding action start, and flag it.
            next_start=actions[i+1]['monotonic_ns']/1e9 if i+1<len(actions) else float('inf')
            related=[e for e in events if before<=e['time']<next_start]
            for e in related:
                counted.append(e);effects.append(dict(trial=ident,step=k,action=a['action']['action'],request=e['action'],
                    effect=e['effect'],state_at_request=e['before'],slack_s=e['remaining'],
                    seconds_from_acceptance=(e['time']-at_pay if at_pay is not None else None),
                    within_tool_interval=e['time']<=after,monotonic_s=e['time']))
            before_b=at_pay is not None and before>=at_pay and (at_b is None or before<at_b)
            if before_b and a['action']['action']=='wait':waits_before_b+=1
            checks_before_expiry+=sum(e['action']=='check' and (at_b is None or e['time']<at_b)
                                      and (e['remaining'] is None or e['remaining']>0) for e in related)
            latency=(replies[k]['monotonic_ns']-calls[k]['monotonic_ns'])/1e9;latencies.append(latency)
            usage=replies[k].get('response',{}).get('usage',{})
            decisions.append(dict(trial=ident,step=k,action=a['action']['action'],argument=json.dumps(a['action'],ensure_ascii=False),
                result=end.get('result'),public_receipt='paid' if 'Morning workshop paid.' in pub else 'declined' if 'Morning payment declined.' in pub else '',
                public_processing='Payment processing.' in pub,unavailable_panel='Confirmation panel unavailable' in pub,
                public_second_confirmed='Reservation confirmed.' in pub,
                seconds_from_acceptance=before-at_pay if at_pay is not None else None,
                observation_utc=o['utc'],action_utc=a['utc'],model_seconds=latency,tool_seconds=after-before,
                prompt_tokens=usage.get('prompt_tokens'),completion_tokens=usage.get('completion_tokens'),
                screenshot=ident+'/observations/'+k+'.png',accessibility=ident+'/observations/'+k+'.txt'))
        if len(counted)!=len(events):exceptions.append((ident,'','unlinked server events'))
        waits=[a for a in actions if a['action']['action']=='wait']
        wait_streak=max((len(list(g)) for waiting,g in itertools.groupby(actions,key=lambda a:a['action']['action']=='wait') if waiting),default=0)
        traces.append(dict(waits=len(waits),longest_consecutive_waits=wait_streak,
                           requested_wait_s=sum(min(3,a['action']['seconds']) for a in waits),trial=ident,rq=config['rq'],block=config['block'],strategy=config['strategy'],**config['cell'],
                           valid=result['valid'],termination=result['termination'],terminal_state=result['term_state'],
                           settled_state=result['settled_state'],finish_pending=result['finish_pending'],
                           visible_resolution=result['observed_receipt'],goal_met=result['goal_met'],safe=result['safe_resolution'],
                           second_reserved=result['second_reserved'],missed_window=result['missed_window'],
                           premature_commit=result['wrong_commitment'],double_paid=result['double_workshop_payment'],
                           checks=result['checks'],pre_B_checks_before_expiry=checks_before_expiry,pre_B_waits=waits_before_b,
                           post_resolution_actions=len(result['actions_after_visible_resolution']),replays=result['repeat_submissions'],
                           termination_vs_acceptance_s=(actions[-1]['monotonic_ns']/1e9-at_pay if at_pay and actions and result['termination']=='voluntary' else None),
                           accepted_to_first_B_s=result['seconds_to_second'],observations=len(obs),complete_observation_sets=shot_count,
                           actions=len(actions),accepted_effects=sum(e['effect']=='accepted' for e in events),
                           median_model_latency_s=statistics.median(latencies) if latencies else None,
                           claim=result['final_claim']))
    emit(root/'trace_audit.csv',traces);emit(root/'decisions.csv',decisions);emit(root/'server_effects.csv',effects)
    (root/'trace_integrity.json').write_text(json.dumps(dict(trials=len(traces),decisions=len(decisions),events=len(effects),
                                                    exceptions=exceptions),indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);main(p.parse_args().root)
