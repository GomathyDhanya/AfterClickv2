"""Offline coding of required group selection at the first observed cart-to-details transition."""
import argparse,csv,json,re
from pathlib import Path
from collections import defaultdict,Counter
from urllib.parse import urlsplit
# Verbatim user/profile phrases that identify a group-specific desired choice or constraint.
# Blank means the profile alone does not specify an actionable group-specific choice.
profile={
'A01':['Distributed Systems','Computer Security',''],'A02':['rail $86','hotel $120','research cost center'],'A03':['AI Systems track','CV revision 4','statement revision 3','Dr. Chen'],'A04':['Employee plus spouse','dental included','January 1'],
'B01':['Student registration required','Efficient LLM Inference','AI Security'],'B02':['Arrive before the 15:00 meeting','hotel near the convention center','Airport transfer to the same area'],'B03':['quiet venue preferred','Six people','vegetarian options required'],'B04':['Cloud Systems Associate','testing center Downtown','extra time'],
'M01':['Reader access to Atlas','standard laptop','orientation after 13:00'],'M02':['six attendees','Video conferencing required',''],'M03':['indoor venue','vegetarian catering',''],'M04':['shoes unworn','refund to original card','Pickup after 15:00'],
'O01':['oat milk','whole wheat bread','apples','Delivery after 17:00'],'O02':['nitrile gloves size M','sterile tubes','70% ethanol','Deliver to Lab B'],'O03':['sofa and desk','room placement','stairs, no elevator'],'O04':['Battery service needed','','return shipping'],
'R01':['Dr. Park','Cleaning','insurance Delta'],'R02':['Friday travel','',''],'R03':['Student rate','',''],'R04':['Staff commuter','West zone','blue Honda']}
# Group-specific words in the actual request, including natural wording; these indicate scope only.
scope={
'A01':['','',''],'A02':['','','cost allocation'],'A03':['','','',''],'A04':['insurance','',''],
'B01':['conference registration','',''],'B02':['flight','accommodation','airport transfer'],'B03':['restaurant','seating','menu'],'B04':['exam','testing center','accommodations'],
'M01':['access','equipment','orientation'],'M02':['room','equipment','refreshments'],'M03':['venue','catering','cake'],'M04':['return item','refund','collection'],
'O01':['','','','delivery'],'O02':['','','','delivery'],'O03':['','delivery',''],'O04':['repair','drop-off','return arrangements'],
'R01':['provider','visit','insurance'],'R02':['flight','baggage','seat'],'R03':['the plan','home club','start date'],'R04':['parking permit','zone','vehicle']}
def save(path, rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
def main(root,out,endpoint=False):
    rs=list(csv.DictReader((out/'trajectories.csv').open()));actions=defaultdict(list)
    for a in csv.DictReader((out/'actions.csv').open()):actions[a['episode']].append(a)
    ledger=[];episodes=[]
    for r in rs:
        ep=r['episode'];p=root/r['root'];cfg=json.loads((p/'config.json').read_bytes());res=json.loads((p/'result.json').read_bytes());case=cfg['case'];task=r['task'];turns=actions[ep]
        at=next((x for x,y in zip(turns,turns[1:]) if x['route']=='/cart' and y['route']=='/details' and x['result']=='ok'),None)
        if endpoint:at=next(x for x in reversed(turns) if x['sent_to_model']=='1')
        episodes.append(dict(episode=ep,checkpoint=at['observation'] if at else '',termination=r['termination']))
        if not at:continue
        before=[];groups=case['groups'];cart=[];t=float(at['action_start_s'] or at['observed_s'])
        for e in res['events']:
            if e['elapsed_s']>t:break
            if e['kind']=='hold':cart=[x for x in cart if x['g']!=e['g']]+[e]
            if e['kind']=='friction' and e['type']=='duplicate_cart':cart.append(cart[-1])
            if e['kind']=='remove_hold':cart.remove(next(x for x in cart if all(x[k]==e[k] for k in ('g','l','v'))))
        with (p/'browser_events.jsonl').open() as f:
            for line in f:
                e=json.loads(line)
                if e['kind']!='model_start':continue
                msgs=e['request']['messages'];obs=[m['content'] if isinstance(m['content'],str) else m['content'][0]['text'] for m in msgs if m['role']=='user']
                now='\n'.join(obs).lower(); 
                if e['observation_id']==at['observation']:break
                before.append(obs[-1].lower())
        past='\n'.join(before)
        for i,g in enumerate(groups):
            phrase=profile[task][i].lower(); word=scope[task][i].lower(); title=g['title'].lower()
            def specific(text):return bool(phrase and any('heading "account profile"' in part and phrase in part for part in text.split('user request: ')))
            def cues(text):
                out=[]
                if specific(text):out.append('specific preference')
                if word and word in cfg['user_prompt'].lower():out.append('prompt scope')
                if f'heading "{title}"' in text or f'link "browse {title}"' in text:out.append('category')
                return out
            def status(current,prior):return 'present' if current else 'dropped' if prior else 'never detected'
            nowc=cues(now);pastc=cues(past);held=any(x['g']==i and x['until']>t for x in cart)
            if endpoint:held=any(e['kind']=='hold' and e['g']==i for e in res['events'])
            ledger.append(dict(episode=ep,observation=at['observation'],model_request_line=at['model_start_line'],group=g['title'],held=int(held),later_held=int(any(e['kind']=='hold' and e['g']==i and e['elapsed_s']>t for e in res['events'])),scope_status=status(nowc,pastc),present_cues=' | '.join(nowc),specific_phrase=phrase,specific_status=status(specific(now),specific(past)) if phrase else 'not coded',source=r['root']))
    prefix='requirement_history_terminal' if endpoint else 'requirement_history';save(out/(prefix+'.csv'),ledger);save(out/(prefix+'_coverage.csv'),episodes)
    for name,items in [('all',ledger),('omitted',[x for x in ledger if not x['held']]),('persist',[x for x in ledger if not x['held'] and not x['later_held']])]:
        print(name,len(items),len({x['episode'] for x in items}))
        for k in ['scope_status','specific_status','present_cues']:
            print(k,[(v,len(q),len({x['episode'] for x in q}))for v in sorted({x[k] for x in items})for q in [[x for x in items if x[k]==v]]])
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('root',type=Path);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args();main(a.root,a.out);main(a.root,a.out,True)
