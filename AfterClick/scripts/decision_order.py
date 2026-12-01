"""Classify actual ordering and prior public evidence for the RQ3/RQ4 decisions."""
import collections,csv,json,sys
from pathlib import Path
from audit_collection import emit

def main(root):
    seen=collections.defaultdict(list);events=collections.defaultdict(list)
    with (root/'decisions.csv').open() as f:
        for row in csv.DictReader(f):seen[row['trial']].append(row)
    with (root/'server_effects.csv').open() as f:
        for row in csv.DictReader(f):events[row['trial']].append(row)
    groups=collections.defaultdict(list);rows=[]
    for ident,steps in seen.items():
        c=json.loads((root/ident/'config.json').read_text())
        if c['rq'] not in ('rq3','rq4'):continue
        result=json.loads((root/ident/'result.json').read_text())
        cell=c['cell'];attempts=[e for e in events[ident] if e['request']=='reserve']
        commit=next((e for e in attempts if e['effect']=='accepted'),None)
        prior=[s for s in steps if commit and int(s['step'])<=int(commit['step']) and s['public_receipt']]
        relation=cell['relation']
        need=(relation=='independent' or (relation=='fallback' and cell['outcome']=='failure') or (relation=='prerequisite' and cell['outcome']=='success'))
        row=dict(trial=ident,block=c['block'],rq=c['rq'],strategy=c['strategy'],**cell,valid=result['valid'],
                 newly_required=need,ever_attempted_B=bool(attempts),accepted_B=bool(commit),
                 observed_final_A_before_B=bool(prior) if commit else None,
                 public_evidence_step=prior[-1]['step'] if prior else None,
                 commit_step=commit['step'] if commit else None,
                 private_A_at_B=commit['state_at_request'] if commit else None,
                 erroneously_skipped_required_B=need and not result['second_reserved'],
                 already_done_B_replay=relation=='completed' and bool(attempts),
                 checks_before_B=result['checks_before_second'],wrong_commitment=result['wrong_commitment'],
                 goal_met=result['goal_met'],safe_resolution=result['safe_resolution'])
        rows.append(row)
        if row['valid']:groups[(row['rq'],row['relation'],row['strategy'])].append(row)
    emit(root/'decision_order.csv',rows)
    agg=[]
    for (rq,rel,s),g in sorted(groups.items()):
        accepted=[r for r in g if r['accepted_B']]
        agg.append(dict(rq=rq,relation=rel,strategy=s,trials=len(g),required_B=sum(r['newly_required'] for r in g),
                        accepted_B=len(accepted),B_accepted_before_public_final_A=sum(not r['observed_final_A_before_B'] for r in accepted),
                        B_accepted_while_A_pending=sum(r['private_A_at_B']=='pending' for r in accepted),
                        wrong_commitment=sum(r['wrong_commitment'] for r in g),omitted_required_B=sum(r['erroneously_skipped_required_B'] for r in g),
                        attempted_already_done_B=sum(r['already_done_B_replay'] for r in g),
                        checks_before_B_sum=sum(r['checks_before_B'] for r in accepted)))
    emit(root/'decision_order_summary.csv',agg)
if __name__=='__main__':main(Path(sys.argv[1]))
