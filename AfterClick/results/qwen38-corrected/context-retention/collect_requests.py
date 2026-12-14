import concurrent.futures as cf
import hashlib, gzip, json, os, sys, time, urllib.request
from pathlib import Path
from collections import defaultdict
D=Path(__file__).resolve().parent
CACHE=D/'cache'
import csv
with (D/'published/trace_hashes.csv').open() as f:
 trace_hashes={r['episode']:r['trace_sha256'] for r in csv.DictReader(f)}
REV='064b16ab13d71ecd012383fa3dae5b5c0df2f921'
BASE=f'https://huggingface.co/datasets/yaygomii/AfterClick-Qwen38-640/resolve/{REV}/'
expected=defaultdict(dict)
with gzip.open(CACHE/'decisions.jsonl.gz','rt') as f:
 for l in f:
  r=json.loads(l);expected[r['episode']][r['request_line']]=r['observation_id']
assert len(expected)==640
def clean(m):
 c=m.get('content','')
 if isinstance(c,list):c='\n'.join(x.get('text','') for x in c if x.get('type')=='text')
 return {k:v for k,v in m.items() if k not in ['content','reasoning_content']} | {'content':c or ''}
def fetch(ep):
 out=CACHE/'requests'/ep/'requests.json.gz'
 if out.exists():
  try:
   with gzip.open(out,'rt') as f: cached=json.load(f)
   if cached['revision']==REV and cached['trace_sha256']==trace_hashes[ep] and {r['line']:r['obs'] for r in cached['rows']}==expected[ep]:return ep,0,None
  except (OSError,ValueError,KeyError):pass
 for attempt in range(3):
  try:
   rows=[];h=hashlib.sha256();size=0;observations={};line_refs={}
   req=urllib.request.Request(BASE+ep+'/browser_events.jsonl',headers={'User-Agent':'AfterClick research context retention audit'})
   with urllib.request.urlopen(req,timeout=90) as f:
    for n,line in enumerate(f,1):
     h.update(line);size+=len(line)
     # Avoid decoding massive model response payloads; only exact event kind.
     if b'"kind": "model_start"' in line[:100] or b'"kind":"model_start"' in line[:100]:
      e=json.loads(line)
      m=e['request']['messages'];obs=e['observation_id'];line_refs[n]=obs
      rows.append(dict(line=n,obs=obs,step=e['step'],monotonic_ns=e['monotonic_ns'],elapsed_ms=e['elapsed_ms'],messages=[clean(x) for x in m]))
     elif b'"kind": "observation"' in line[:100] or b'"kind":"observation"' in line[:100]:
      e=json.loads(line);observations[e['observation_id']]=e.get('url')
   if h.hexdigest()!=trace_hashes[ep]:raise ValueError(f'Trace hash mismatch: {ep}')
   if line_refs!=expected[ep]:raise ValueError(f'Line references mismatch {len(line_refs)} vs {len(expected[ep])}; difference {set(line_refs)^set(expected[ep])}')
   for row in rows:row['url']=observations.get(row['obs'])
   out.parent.mkdir(parents=True,exist_ok=True)
   tmp=out.with_suffix('.tmp')
   with gzip.open(tmp,'wt',compresslevel=5) as f:json.dump(dict(episode=ep,revision=REV,trace_sha256=h.hexdigest(),raw_bytes=size,rows=rows),f,ensure_ascii=False)
   tmp.replace(out)
   return ep,size,None
  except Exception as e:
   err=repr(e);time.sleep(2**attempt)
 return ep,0,err
if __name__=='__main__':
 start=time.time();errs=[];size=0
 with cf.ThreadPoolExecutor(max_workers=24) as pool:
  for i,fut in enumerate(cf.as_completed([pool.submit(fetch,ep) for ep in expected]),1):
   ep,n,e=fut.result();size+=n
   if e:errs.append([ep,e]);print('ERROR',ep,e,flush=True)
   if i%20==0 or i==640:print(i,'/640',round(size/1e6), 'MB', 'errors',len(errs),'elapsed',round(time.time()-start),flush=True)
 (CACHE/'download_errors.json').write_text(json.dumps(errs,indent=2))
 print('complete',640-len(errs))
 if errs:raise SystemExit(1)
