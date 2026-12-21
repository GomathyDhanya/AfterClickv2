#!/usr/bin/env python3
"""CPU/browser-only prefix replay preflight. Never calls a model or executes the anchor action.
Not a clinical proof of exact counterfactual state; validates semantic snapshot and ARIA,
records timer differences and prefix mismatches, and fails closed. Run from AfterClick/.
"""
import argparse,csv,gzip,hashlib,json,math,re,sys,time,urllib.request,os
from pathlib import Path
from collections import defaultdict
from playwright.sync_api import sync_playwright
from afterclick.workflow_catalog import BY_ID
from afterclick.workflow_world import Workflow,serve
REV='064b16ab13d71ecd012383fa3dae5b5c0df2f921'
SHA='f1180f06675563d4935947939211f7c744648989ae8c49aba1c9280d0de74e1c'
BASE='https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/resolve/'+REV+'/'
class Clock:
 def __init__(self):self.t=0.;self.live_since=None
 def __call__(self):return self.t if self.live_since is None else self.t+time.monotonic()-self.live_since
 def resume(self):
  assert self.live_since is None;self.live_since=time.monotonic()
 def set(self,v):
  assert self.live_since is None;self.t=max(self.t,float(v))

class ReplayClock:
 """Advance browser performance.now()/intervals and the backend from the same trace time.
 Browser fake timers are installed before the initial GET and paused before any replay action.
 The backend remains frozen during each Playwright operation, as in the original preflight.
 """
 EPOCH=1700000000.
 def __init__(self,page,clock):
  self.page=page;self.clock=clock;self.ms=0
  page.clock.install(time=self.EPOCH-1.)
  page.clock.pause_at(self.EPOCH)
 def set(self,v):
  self.clock.set(v)
  ms=round(self.clock.t*1000)
  if ms>self.ms:self.page.clock.fast_forward(ms-self.ms)
  self.ms=ms

def act(page,a):
 k=a['action'];p=page
 if k=='click':p.mouse.click(a['x'],a['y'])
 elif k in ('link','button'):
  loc=p.get_by_role(k,name=a['name'],exact=True);assert loc.count()==1 and loc.is_visible();loc.click(timeout=1500)
 elif k in ('fill','select'):
  loc=p.get_by_label(a['label'],exact=True);assert loc.count()==1 and loc.is_visible()
  if k=='fill':loc.fill(a['text'],timeout=1500)
  else:loc.select_option(label=a['value'],timeout=1500)
 elif k=='type':p.keyboard.insert_text(a['text'])
 elif k=='press':p.keyboard.press(a['key'])
 elif k=='scroll':p.mouse.wheel(0,a['dy'])
 elif k=='back':p.go_back(timeout=2000)
 elif k=='refresh':p.reload(timeout=2000)
 elif k=='wait':p.wait_for_timeout(50) # clock advanced explicitly, no paying wall time
 else:raise ValueError('Prefix contains unsupported action '+k)

def compare(expected,actual,path='',out=None):
 if out is None:out=[]
 if isinstance(expected,dict):
  if not isinstance(actual,dict):out.append(path);return out
  for k,v in expected.items():
   if k in ('seq','monotonic_ns','elapsed_s'):continue
   if k not in actual:out.append(path+'.'+k)
   else:compare(v,actual[k],path+'.'+k,out)
  for k in actual.keys()-expected.keys():out.append(path+'.'+k)
 elif isinstance(expected,list):
  if not isinstance(actual,(tuple,list)) or len(expected)!=len(actual):out.append(path)
  else:
   for i,(x,y) in enumerate(zip(expected,actual)):compare(x,y,f'{path}[{i}]',out)
 elif isinstance(expected,(float,int)) and not isinstance(expected,bool) and isinstance(actual,(float,int)) and any(path.endswith('.'+k) for k in ['until','due','effective_s','submitted_s','created_s']):
  if abs(expected-actual)>.5:out.append(path)
 elif expected!=actual:out.append(path)
 return out

def normalize_aria(s):return re.sub(r'(?<=\s)\d+s\b','<TIMER>',s).strip()
def timer_values(s):return [int(x) for x in re.findall(r'(?<=\s)(\d+)s\b',s)]

def fetch(root,rel):
 p=root/rel
 if not p.exists():
  p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix(p.suffix+'.tmp')
  with urllib.request.urlopen(BASE+rel,timeout=90) as r:tmp.write_bytes(r.read())
  tmp.replace(p)
 return p

def check(browser,anchor,rr,data,out,deep=False,continuation=None,*,on_semantic_restore=None):
 ep=anchor['episode'];target=next(r for r in rr if r['episode']+'#'+r['observation_id']==anchor['id']);cfg=json.loads(fetch(data,ep+'/config.json').read_text());result=json.loads(fetch(data,ep+'/result.json').read_text());expected_aria=fetch(data,ep+'/observations/'+target['observation_id']+'.txt').read_text()
 clock=Clock();w=Workflow(BY_ID[target['task']],cfg['friction'],cfg['deadline'],clock=clock,recovery=cfg['recovery']);w.external_at=cfg['external_at']; prefix=[r for r in rr if r['step']<target['step']];mismatch=[];issue=[];events=result['events']
 with serve(w) as url,browser.new_context(viewport={'width':1100,'height':850}) as ctx:
  page=ctx.new_page();replay_clock=ReplayClock(page,clock);page.goto(url)
  for r in prefix:
   if not r['action'] or r['action_category']=='not_executed':continue
   before=r['private_states'].get('before_action');after=r['private_states'].get('after_action');assert before and after
   # Inference is not repeated. Replay at the first effective action/network event time from the original ledger.
   window=[e for e in events if before['seq']<e['seq']<=after['seq'] and e['kind'] not in ('settlement','external_inventory_change','friction_visible')]
   at=window[0]['elapsed_s'] if window else before['elapsed_s'];replay_clock.set(at)
   try:act(page,r['action'])
   except Exception as ex:
    if r.get('browser_action_result')=='ok':issue.append({'step':r['step'],'error':type(ex).__name__});break
   replay_clock.set(after['elapsed_s'])
   with w.lock:w.tick();actual=w.private_snapshot()
   diff=compare(after,actual)
   if diff:mismatch.append({'step':r['step'],'fields':diff})
  replay_clock.set(target['private_states']['after_observation']['elapsed_s'])
  with w.lock:w.tick();actual=w.private_snapshot()
  diff=compare(target['private_states']['after_observation'],actual);aria=page.locator('body').aria_snapshot();a=timer_values(expected_aria);b=timer_values(aria)
  # Independently check the messages timer against the backend deadline, not against
  # copied recorded text. The original 200 ms interval can leave it one second behind.
  dispatch_expected=max(0,math.ceil(w.notify_end()-w.now())) if page.url.rstrip('/').endswith('/messages') else None
  dispatch_consistent=(dispatch_expected is None or (len(b)==1 and abs(b[0]-dispatch_expected)<=2))
  timer_match=len(a)==len(b) and all(abs(x-y)<=2 for x,y in zip(a,b))
  # Preserve screenshot and text for inspection, not proof of pixel equivalence.
  dest=out/hashlib.sha256(anchor['id'].encode()).hexdigest()[:12];dest.mkdir(exist_ok=True);(dest/'observed.txt').write_text(aria);(dest/'expected.txt').write_text(expected_aria);page.screenshot(path=str(dest/'replay.png'))
  report=dict(id=anchor['id'],prefix_steps=len(prefix),prefix_errors=issue,prefix_snapshot_mismatch=mismatch,anchor_snapshot_difference=diff,aria_equivalent=normalize_aria(aria)==normalize_aria(expected_aria),timer_expected=a,timer_observed=b,timer_match=timer_match,dispatch_seconds_backend=dispatch_expected,dispatch_timer_consistent=dispatch_consistent,replay_clock_ms=replay_clock.ms,route=page.url.split('/')[-1],passed=not issue and not mismatch and not diff and normalize_aria(aria)==normalize_aria(expected_aria) and timer_match and dispatch_consistent,exact_restoration=False)
  if deep and report['passed']:
   from recovery_provenance import audit
   try:
    report['provenance']=audit(anchor,prefix+[target],cfg,result,w,page,dest,data,fetch)
   except Exception as ex:
    report['provenance_error']=repr(ex)
   p=report.get('provenance',{})
   report['deep_passed']=bool(p.get('event_ledger',{}).get('matches') and p.get('pixels_identical') and p.get('same_full_harness_source'))
  if continuation is not None and report.get('deep_passed'):
   report['continuation']=continuation(anchor,prefix+[target],cfg,w,page,clock,dest,report)
  if on_semantic_restore is not None and report['passed']:
   report['measurement']=on_semantic_restore(cfg,w,page,replay_clock,report)
  return report

def main():
 p=argparse.ArgumentParser();p.add_argument('--decisions',type=Path,required=True);p.add_argument('--anchors',type=Path,required=True);p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--limit',type=int,default=8);p.add_argument('--chromium',default=None);p.add_argument('--deep',action='store_true');args=p.parse_args();args.out.mkdir(parents=True,exist_ok=True)
 anchors=[r for r in csv.DictReader(args.anchors.open()) if r['pilot_candidate']=='True'][:args.limit];assert anchors
 op=gzip.open if args.decisions.suffix=='.gz' else open;h=hashlib.sha256();rows=defaultdict(list);wanted={x['episode'] for x in anchors}
 with op(args.decisions,'rb') as f:
  for line in f:h.update(line);r=json.loads(line);rows[r['episode']].append(r) if r['episode'] in wanted else None
 assert h.hexdigest()==SHA
 reports=[]
 with sync_playwright() as pw:
  browser=pw.chromium.launch(headless=True,executable_path=args.chromium,args=['--no-sandbox'])
  for a in anchors:
   try:reports.append(check(browser,a,sorted(rows[a['episode']],key=lambda r:r['step']),args.root,args.out,args.deep))
   except Exception as ex:reports.append(dict(id=a['id'],passed=False,exact_restoration=False,error=repr(ex)))
   print(json.dumps(reports[-1]),flush=True);(args.out/'preflight.json').write_text(json.dumps(reports,indent=2))
  browser.close()
 if not all(r['passed'] for r in reports):raise SystemExit('Restoration preflight failed; no paid inference. Inspect differences.')
 if args.deep and not all(r.get('deep_passed') for r in reports):raise SystemExit('Deep provenance check incomplete; inspect report and image differences. No paid inference.')
 print('Prefix and semantic checks passed. Still validate full retained request history and timing before continuation.')
if __name__=='__main__':main()
