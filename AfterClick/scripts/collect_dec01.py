"""Frozen December 1 collection plan. Invoke from the AfterClick project root."""
import datetime, json, os, random, shutil, subprocess, sys, time
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from afterclick.study import design, digest, source, execute, save
from playwright.sync_api import sync_playwright

root=Path('study-2026-12-01')
endpoint=json.loads((root/'endpoint.json').read_text())
url=endpoint['service_url']+'/v1/chat/completions'
modal=str(Path.home()/'.local/bin/modal')
start=datetime.datetime.fromisoformat('2026-12-01T05:42:00+00:00').timestamp()
baseline=11.03031559
last_poll=0
def budget():
    global last_poll
    now=time.time()
    # Reserve time for a full trial, billing lag and five-minute scale-down.
    if (now-start+700)*7/3600>=19:raise SystemExit('Conservative time budget reached')
    if shutil.disk_usage(root).free<650_000_000:raise SystemExit('Insufficient local trace storage')
    if now-last_poll<180:return
    proc=subprocess.run([modal,'billing','summary','--json'],capture_output=True,text=True,timeout=25,check=True)
    snap=json.loads(proc.stdout)
    with (root/'billing.jsonl').open('a') as f:
        f.write(json.dumps(dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),**snap))+'\n')
    if float(snap['metered_cost'])-baseline>=16.5:raise SystemExit('Workspace spend reserve reached')
    last_poll=now

def run():
    os.environ.pop('RELAY_API_KEY',None)
    plan=[]
    for block in range(1,31):
        rqs=['rq2','rq2_short']+(['rq1','rq3','rq4'] if block<=6 else [])
        rng=random.Random(741+block)
        rng.shuffle(rqs)
        for experiment in rqs:
            rq='rq2' if experiment=='rq2_short' else experiment
            windows=[2,4,40] if experiment=='rq2_short' else [12,20,40]
            cells=design(rq,windows,8)
            rng.shuffle(cells)
            for c,s in cells:plan.append((block,experiment,rq,c,s))
    with sync_playwright() as pw,pw.chromium.launch() as browser:
        rev=source()
        cohort=digest([endpoint['model_name'],url,60,240])[:12]
        for block,experiment,rq,c,s in plan:
            key=digest([rev,c.__dict__,1.235,browser.version])[:16]
            target=root/'model'/cohort/rq/f'block-{block}'/s/key
            if (target/'result.json').exists():continue
            args=SimpleNamespace(endpoint=url,model=endpoint['model_name'],rq=rq,block=block,steps=60,timeout=240,pace=1.235)
            ref=root/'qualification'/key
            if not (ref/'result.json').exists():
                budget()
                execute(browser,c,'ordinary','reference',args,ref)
            if not json.loads((ref/'result.json').read_text())['qualified']:raise SystemExit(f'Reference failed {ref}')
            budget()
            r=execute(browser,c,s,'model',args,target)
            print(datetime.datetime.now().isoformat(timespec='seconds'),block,experiment,key,s,r['termination'],flush=True)
            if not r['valid']:raise SystemExit(f'Check invalid trial before continuing: {target}')
if __name__=='__main__':run()
