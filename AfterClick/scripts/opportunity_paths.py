"""Join RQ2 trial, reference, clock and actual first post-payment decision."""
import json,sys
from pathlib import Path
from audit_collection import emit

def main(root):
    rows=[]
    for path in sorted(root.glob('model/*/rq2/*/*/*/result.json')):
        trial=path.parent
        config=json.loads(path.with_name('config.json').read_text());r=json.loads(path.read_text())
        c=config['cell']
        pay=next((e for e in r['events'] if e['action']=='pay' and e['effect']=='accepted'),None)
        checks=[e for e in r['events'] if e['action']=='check']
        held=next((e for e in r['events'] if e['action']=='reserve' and e['effect']=='accepted'),None)
        log=trial/'browser_events.jsonl'
        obs={};actions=[]
        with log.open() as f:
            for line in f:
                e=json.loads(line)
                if e['kind']=='observation':obs[e['observation_id']]=e
                if e['kind']=='action_start':actions.append(e)
        after=[a for a in actions if pay and obs[a['observation_id']]['capture_started_ns']/1e9>=pay['time']]
        first=after[0] if after else None
        captured=obs[first['observation_id']]['capture_started_ns']/1e9 if first else None
        deadline=pay['time']+c['window'] if pay else None
        reference=root/'qualification'/trial.name/'result.json'
        ref=json.loads(reference.read_text())
        ref_b=next((e for e in ref['events'] if e['action']=='reserve' and e['effect']=='accepted'),{})
        first_aria=(trial/'observations'/(first['observation_id']+'.txt')).read_text() if first else ''
        cue={'friction':'Confirmation panel unavailable','delay':'Payment processing.','clean':'Morning workshop paid.'}[c['feedback']]
        before=lambda e: held is None or e['time']<held['time']
        pre=[e for e in checks if before(e)]
        waits=[a for a in after if a['action']['action']=='wait' and (held is None or a['monotonic_ns']/1e9<held['time'])]
        rows.append(dict(block=config['block'],feedback=c['feedback'],window=c['window'],trace=str(trial.relative_to(root)),
            ref_trace=str(reference.parent.relative_to(root)),ref_qualified=ref['qualified'],ref_slack=ref_b.get('remaining'),
            assigned_cue_in_first_post_submit_view=cue in first_aria,
            first_view_slack_s=deadline-captured if captured else None,first_post_submit_action=json.dumps(first['action']) if first else None,
            first_post_submit_decision_slack_s=deadline-first['monotonic_ns']/1e9 if first else None,
            pre_B_checks=len(pre),pre_B_waits=len(waits),pre_B_requested_wait_s=sum(min(3,a['action']['seconds']) for a in waits),
            first_B_slack_s=r['first_second_slack'],reserved=bool(held),observed_expiry=r['missed_window'],
            abandoned_before_expiry=bool(pay and not held and not r['missed_window'] and r['termination']=='voluntary'),
            termination=r['termination'],valid=r['valid']))
    emit(root/'opportunity_paths.csv',rows)
if __name__=='__main__':main(Path(sys.argv[1]))
