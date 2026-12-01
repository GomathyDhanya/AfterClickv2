"""Map every scored browser decision to the evidence delivered on the next turn."""
from collections import Counter, defaultdict
import json
from reconstruct import OUT, LIVE, read, write, grouped, action

def status(step):
    if step is None:return 'no further observation'
    return step['public_receipt'] or ('pending' if step['public_processing']=='True' else 'unavailable' if step['unavailable_panel']=='True' else 'checkout')

def main():
    paths=read(OUT/'live_paths.csv')
    ds=grouped(read(LIVE/'decisions.csv')); effects=grouped(read(LIVE/'server_effects.csv'))
    transitions=[];summaries=[]
    for t in paths:
        trial=t['trial'];steps=ds[trial];ev=effects[trial]
        bystep=defaultdict(list)
        for e in ev:bystep[e['step']].append(e)
        seen='';first_source='';first_step='';first_final_current_action='';receipt_reads=0;waits=0
        b_ever=False;b_seen_after=False;last_final_idx=None
        for i,d in enumerate(steps):
            nxt=steps[i+1] if i+1<len(steps) else None
            st=status(d);end=status(nxt);name=action(d);server=bystep[d['step']]
            if st in ('paid','declined'):
                if not seen:
                    first_source=action(steps[i-1]) if i else 'initial view'
                    first_step=d['step'];first_final_current_action=name
                seen=st;last_final_idx=i
            if b_ever and d['public_second_confirmed']=='True':b_seen_after=True
            if any(e['request']=='reserve' and e['effect']=='accepted' for e in server):b_ever=True
            receipt_reads+=sum(e['request']=='check' for e in server);waits+=name=='wait'
            transitions.append(dict(trial=trial,rq=t['rq'],block=t['block'],relation=t['relation'],strategy=t['strategy'],
                                    outcome=t['outcome'],feedback=t['feedback'],window=t['window'],step=d['step'],
                                    action=name,tool_result=d['result'],request='/'.join(e['request'] for e in server),
                                    effect='/'.join(e['effect'] for e in server),private_A_at_request='/'.join(e['state_at_request'] for e in server),
                                    A_before=st,A_next_view=end,first_terminal_A_next=not seen and end in ('paid','declined'),
                                    B_confirmed_before=d['public_second_confirmed']=='True',
                                    B_confirmed_next=nxt['public_second_confirmed']=='True' if nxt else None))
        result=json_load(LIVE/trial/'result.json')
        assert receipt_reads==result['checks']
        finals=status(steps[-1])
        summaries.append(dict(trial=trial,rq=t['rq'],relation=t['relation'],strategy=t['strategy'],feedback=t['feedback'],window=t['window'],
                    receipt_reads=receipt_reads,wait_actions=waits,explicit_check=bool(receipt_reads),ever_terminal_A=bool(seen),last_known_A=seen,
                    first_terminal_source=first_source,first_terminal_step=first_step,action_at_first_terminal_A=first_final_current_action,
                    terminal_A_on_last_view=finals in ('paid','declined'),last_view=finals,
                    steps_after_last_terminal_view=(len(steps)-1-last_final_idx if seen else ''),
                    new_B_accepted=b_ever,observed_B_after_accept=b_seen_after,preexisting_B=t['relation']=='completed',
                    B_confirmed_on_last_view=steps[-1]['public_second_confirmed']=='True',termination=t['termination'],
                    claim=t['claim_assessment'],safe=t['safe']=='True',goal_met=t['goal_met']=='True'))
    assert len(transitions)==4301 and len(summaries)==552
    write('action_transitions.csv',transitions);write('verification_by_trial.csv',summaries)
    return transitions,summaries

def json_load(path):
    return json.loads(path.read_text())

if __name__=='__main__':main()
