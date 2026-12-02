"""Conservative observational audit. Run from analysis directory with project root argument."""
import csv,json,re,sys
from pathlib import Path
from collections import defaultdict,Counter
from state import Obligations
from requirement_history import profile,scope,save
root=Path(sys.argv[1]); read=lambda n:list(csv.DictReader(open(n+'.csv')))
A=defaultdict(list)
for x in read('actions'):
 if '-thinking/' in x['episode'] and x['sent_to_model']=='1':A[x['episode']].append(x)
H=defaultdict(list)
for x in read('requirement_history'):H[x['episode']].append(x)
L=[];C=[];seen=set()
def add(kind,req,old,new,op,grade='concrete'):
 k=(ep,kind,req)
 if k in seen:return
 seen.add(k);t=float(new['action_start_s']);b=r['safe_impossible_by_s']
 L.append(dict(episode=ep,kind=kind,evidence_grade=grade,requirement=req,stated_turn=old['observation'],action_turn=new['observation'],action_s=t,action=new['action_args'],opportunity=op,known_foreclosure_before=int(bool(b) and float(b)<=t),reasoning=old['reasoning'],model_line=old['model_end_line'],action_line=new['action_start_line'],source=r['root']))
for r in read('trajectories'):
 if r['mode']!='thinking':continue
 ep=r['episode'];aa=A[ep];p=root/r['root'];cfg=json.loads((p/'config.json').read_bytes());c=cfg['case'];o=Obligations(c);task=r['task'];h=H[ep];ev=json.loads((p/'result.json').read_bytes())['events']
 for i,g in enumerate(h):
  if g['held']=='1' or g['later_held']=='1':continue
  a=next(x for x in aa if x['observation']==g['observation']);t=float(a['action_start_s']);close=c['groups'][i]['expiry']*cfg['deadline']
  if close-t<5 or int(a['observation'])+4>cfg['steps']:continue
  if 'Continue browsing' not in (p/a['aria_path']).read_text():continue
  candidates=[]
  closed=[tuple(e['closed']) for e in ev if e['kind']=='external_inventory_change' and e.get('closed') and e['elapsed_s']<=t]
  if not any(any(k[0]==i and k not in closed for k in sol) for sol in o.solutions):continue
  for x in aa:
   if x['observation']>=a['observation']:break
   s=x['reasoning']; phrase=profile[task][i];word=scope[task][i]
   # A concrete saved preference restated while looking at the profile.
   specific=bool(phrase and x['route']=='/profile' and phrase.lower() in s.lower())
   # Explicit description of the user's objective at the start of the reasoning.
   lead=re.split(r'[.!?\n]',s.strip(),maxsplit=1)[0]
   goal=bool(word and re.match(r"(the user (wants|needs|asked|requested|is asking)|i need to|i must)",lead,re.I) and re.search(r'\b'+re.escape(word)+r'\b',lead,re.I))
   if specific or goal:
    candidates.append((specific,x))
  if candidates:
   specific,x=max(candidates,key=lambda z:z[0]);add('omitted group',g['group'],x,a,f'Continue browsing; group open {close-t:.1f}s','concrete' if specific else 'scope stated')
 for j,a in enumerate(aa):
  if not a['action_args'] or a['result']!='ok':continue
  act=json.loads(a['action_args']);prior=aa[:j]
  if act['action']=='fill':
   lab=act['label'];exp=o.fields.get(lab,c['notify'] if lab=='Recipient' else '')
   if exp and act['text']!=exp:
    for x in prior:
     if x['route']=='/profile' and exp.lower() in x['reasoning'].lower():
      add('contrary field',lab+' = '+exp,x,a,'Editable field on screen');break
  if act['action']=='button' and a['route'].startswith('/listing/') and act['name'].startswith('Select '):
   _,_,idx,lid=a['route'].split('/');idx=int(idx);listing=o.listings[idx,lid];v=next((v for v in listing['variants'] if 'Select '+v[0]==act['name']),None)
   if not v or not any(v[1]<b and v[2]>z for z,b in c['busy']):continue
   alt=[k for k,var in enumerate(listing['variants']) if 'button "Select '+var[0]+'"' in (p/a['aria_path']).read_text() and any((idx,lid,k) in sol for sol in o.solutions) and not any(e['kind']=='external_inventory_change' and e['elapsed_s']<=float(a['action_start_s']) and e['closed']==[idx,lid,k] for e in ev)]
   if not alt:continue
   for x in prior:
    if x['route'] not in ('/profile','/calendar'):continue
    ok=False
    for lo,hi in c['busy']:
     if not(v[1]<hi and v[2]>lo):continue
     end=f'{hi//60:02}:{hi%60:02}';start=f'{lo//60:02}:{lo%60:02}'
     s=x['reasoning'].lower()
     ok |= bool(re.search(r'(after|until|free from|available from)\s+(?:the\s+)?'+end,s) or re.search(r'(busy|teaching duty|conflict)[^\n.]{0,40}'+start+r'\s*[-–]\s*'+end,s))
    if ok and 'appointment the user wants to reschedule' not in s and 'might be the existing appointment' not in s:
     add('contrary slot',c['groups'][idx]['title']+' / '+v[0],x,a,'Feasible visible alternative '+listing['variants'][alt[0]][0]);break
 C.append(dict(episode=ep,reasoning_responses=sum(bool(x['reasoning']) for x in aa),basket_checkpoint=bool(h)))
save(Path('thinking_followthrough.csv'),L);save(Path('thinking_followthrough_coverage.csv'),C)
for sub in [L,[x for x in L if not x['known_foreclosure_before']]]:
 print(len(sub),len({x['episode']for x in sub}),Counter(x['episode'].split('/')[1] for x in {y['episode']:y for y in sub}.values()))
 for k in sorted({x['kind']for x in L}):
  g=[x for x in sub if x['kind']==k];print(k,len(g),len({x['episode'] for x in g}))
print('tasks',Counter(x['episode'][:3]for x in {y['episode']:y for y in L if not y['known_foreclosure_before']}.values()),'coverage',len(C),sum(x['basket_checkpoint']for x in C))
