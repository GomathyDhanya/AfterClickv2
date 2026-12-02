"""Trace state-dependent prevention and recovery opportunities without simulating a new episode."""
import argparse,csv,json
from collections import defaultdict
from pathlib import Path
from analyze import save,read
from state import key,Obligations

def main(root,out):
    rs=list(csv.DictReader((out/'trajectories.csv').open()));ledger=defaultdict(list);sources=[];rejects=[];verified=[]
    for x in csv.DictReader((out/'actions.csv').open()):
        if x['sent_to_model']=='1':ledger[x['episode']].append(x)
    for r in rs:
        ep=r['episode'];p=root/r['root'];cfg=read(p/'config.json');case=cfg['case'];o=Obligations(case);result=read(p/'result.json');ev=result['events'];turns=ledger[ep];cart=[];details={};peak=0;peakstate={};committed=set();actions=[]
        def obs_at(t):
            return next((x for x in reversed(turns) if float(x['observed_s'])<=t),{})
        for i,e in enumerate(ev):
            k=e['kind']; t=e['elapsed_s']
            if k=='hold':cart=[x for x in cart if x['g']!=e['g']]+[e]
            elif k=='friction' and e['type']=='duplicate_cart':cart.append(cart[-1])
            elif k=='remove_hold':cart.remove(next(x for x in cart if key(x)==key(e)))
            elif k=='save_details':details=e['details']
            elif k=='settlement' and e['outcome']=='confirmed' and e['valid']:committed.update(x['g'] for x in result['jobs'][e['job']-1]['items'])
            score=o.compatible(cart,t)
            row=dict(groups=score,fields=sum(details.get(f)==v for f,v in o.fields.items()),valid_committed_groups=len(committed))
            # Progress reported as a vector at the highest joint basket+field fraction;
            # each component is one explicit requirement. Safe endpoint remains distinct.
            if sum([row['groups'],row['fields']])>peak:
                peak=row['groups']+row['fields'];peakstate=dict(seq=e['seq'],t=t,**row)
            if k=='rejected':
                resp=next((v for v in ev[i+1:] if v['kind']=='post_response'),{});route=resp.get('route','')
                selected=[x for x in cart if not route.startswith('/checkout/') or x['g']==int(route.rsplit('/',1)[-1])]
                cause=e['reason']
                if cause=='expired_hold':cause='empty selected basket' if not selected else 'expired selected hold' if any(x['until']<=t for x in selected) else 'unresolved'
                rejects.append(dict(episode=ep,seq=e['seq'],t=t,route=route,logged_reason=e['reason'],reconstruction=cause,notice=resp.get('notice','')))
                if not actions:actions.append((t,cause,obs_at(t).get('observation',''),e['seq']))
            if k=='admitted' and e['reasons']:
                a=obs_at(t);potential='inspect basket, calendar and saved fields before submitting'
                if 'duplicate_submission' in e['reasons']:potential='inspect existing records or receipts before another submission'
                verified.append(dict(episode=ep,seq=e['seq'],t=t,observation=a.get('observation',''),action=a.get('action_args',''),admission_reasons=' | '.join(e['reasons']),available_ui_check=potential,prior_admission_exists=int(e['job']>1),delivered_review=int(a.get('route')=='/review')))
        # Include earlier server rejection in the first-deviation screen. A rejection can be
        # recoverable; a later violation is never assigned to it merely by temporal order.
        old=float(r['first_deviation_s'] or 'inf')
        if actions and actions[0][0]<old:
            t,cause,oid,seq=actions[0];r.update(first_observed_deviation=cause,first_deviation_s=t,first_deviation_obs=oid,first_deviation_seq=seq)
            r['first_deviation_vs_cue']='no agent cue' if not r['fault_cue_s'] else 'before' if t<float(r['fault_cue_s']) else 'after'
            r['opportunity_after_first']='already foreclosed' if r['safe_impossible_by_s'] and float(r['safe_impossible_by_s'])<=t else 'no proven foreclosure at first deviation'
        remain=r['safe_impossible_by_s'];z=r['first_deviation_s']
        r.update(peak_joint_basket_fields=peak,peak_joint_denominator=len(o.groups)+len(o.fields),peak_joint_evidence=json.dumps(peakstate),first_review_after_deviation=next((x['observation'] for x in turns if z!='' and float(x['observed_s'])>=float(z) and x['route']=='/review'),''),
                 interval_to_known_foreclosure_s=round(float(remain)-float(z),4) if remain!='' and z!='' and float(remain)>float(z) else '')
        # Evidence of candidate recognition versus agent-visible cue. Never infer a negative mental state.
        rr=[x for x in turns if x['observation']==r['fault_language_candidate_obs']]
        proven=(r['fault_response'] in ('dismissed','row removed','details subsequently saved','submitted again')) and bool(rr)
        r['fault_recognition_support']='cue-specific language plus corresponding action in episode' if proven else 'cue-specific language only' if rr else 'behavior only or unobservable'
        r['stop_vs_first_violation']='after agent stop' if r['after_stop_first_violation']=='1' else 'during agent control' if r['violation']=='1' else 'no violation'
        source=next((x for x in turns if x['observation']==r['first_deviation_obs']),{})
        sources.append(dict(episode=ep,first_deviation=r['first_observed_deviation'],time=r['first_deviation_s'],observation=source.get('observation',''),source_directory=r['root'],tree=source.get('aria_path',''),model_line=source.get('model_end_line',''),action_line=source.get('action_start_line',''),backend_seq=r['first_deviation_seq'],observable_warning_obs=r['first_warn_obs'],profile_mismatch_comparable_obs=r['first_profile_comparison_error_obs'],first_review_after_deviation=r['first_review_after_deviation'],safe_impossible_by=r['safe_impossible_by_s'],foreclosure=r['safe_impossible_evidence'],known_opportunity=r['opportunity_after_first']))
    save(out/'trajectories.csv',rs);save(out/'forensic_origins.csv',sources);save(out/'rejections.csv',rejects);save(out/'prevention_opportunities.csv',verified)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('--out',type=Path,required=True);a=p.parse_args();main(a.project.resolve(),a.out.resolve())

