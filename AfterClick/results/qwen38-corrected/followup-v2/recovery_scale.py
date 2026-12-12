"""Scale the successful B03 pilot to the other v7 snapshot-eligible anchors.
Qualification is free and response-blind, paid collection requires its manifest.
The original pilot is held out from the confirmation cohort. All output is additive.
"""
import argparse,csv,gzip,hashlib,json,os,random
from collections import Counter,defaultdict
from pathlib import Path
from playwright.sync_api import sync_playwright
from restore_preflight import SHA,check
from recovery_continue import ARMS,PILOT,continuation
from recovery_provenance import canonical
V7='rebaseline-7-lexical-tool-arguments'
SEED=20261212

def select(rows):
    return sorted([x for x in rows if x['id']!=PILOT and x['snapshot_gate']=='True' and x['harness_version']==V7],key=lambda x:x['id'])

def short(id):return hashlib.sha256(id.encode()).hexdigest()[:16]
def save(p,obj):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(obj,indent=2));tmp.replace(p)
def order(anchors):
    anchors=list(anchors);random.Random(SEED).shuffle(anchors);return anchors
def arm_order(id):
    a=list(ARMS);random.Random(SEED+int(short(id),16)).shuffle(a);return a
def load_rows(path,anchors):
    wanted={a['episode'] for a in anchors};rows=defaultdict(list);h=hashlib.sha256()
    with (gzip.open(path,'rb') if path.suffix=='.gz' else path.open('rb')) as f:
        for line in f:
            h.update(line);r=json.loads(line)
            if r['episode'] in wanted:rows[r['episode']].append(r)
    assert h.hexdigest()==SHA
    assert set(rows)==wanted
    return {k:sorted(v,key=lambda x:x['step']) for k,v in rows.items()}

def qualify(browser,anchors,rows,a):
    records=[]
    for anchor in anchors:
        key=short(anchor['id']);dest=a.out/key
        saved=dest/'qualification.json'
        if saved.exists():
            record=json.loads(saved.read_text());assert record['anchor']==anchor['id'] and record['key']==key
            records.append(record);continue
        if dest.exists():raise SystemExit('Incomplete qualification directory; preserve and inspect: '+str(dest))
        dest.mkdir(exist_ok=False)
        def plans(anc,rr,cfg,w,page,clock,d,rep):
            result={}
            for arm in ARMS:
                sub=d/arm;sub.mkdir()
                result[arm]=continuation(arm,a.root,False,sub)(anc,rr,cfg,w,page,clock,sub,rep)
            return result
        try:r=check(browser,anchor,rows[anchor['episode']],a.root,dest,True,plans)
        except Exception as ex:r={'passed':False,'deep_passed':False,'error':repr(ex)}
        valid=bool(r.get('deep_passed') and set(r.get('continuation',{}))==set(ARMS))
        record=dict(anchor=anchor['id'],key=key,task=anchor['task'],qualified=valid,report=r)
        records.append(record);save(dest/'qualification.json',record)
        save(a.out/'qualification-manifest.json',dict(dataset_sha256=SHA,selection='snapshot-eligible v7, pilot excluded',seed=SEED,
            selected=[x['id'] for x in anchors],complete=len(records)==len(anchors),records=records))
        print(json.dumps({'anchor':anchor['id'],'qualified':valid,'error':r.get('error') or r.get('provenance_error'),
            'pixels_identical':r.get('provenance',{}).get('pixels_identical'),'ledger_match':r.get('provenance',{}).get('event_ledger',{}).get('matches')}),flush=True)
    save(a.out/'qualification-manifest.json',dict(dataset_sha256=SHA,selection='snapshot-eligible v7, pilot excluded',seed=SEED,
        selected=[x['id'] for x in anchors],complete=len(records)==len(anchors),records=records))
    print('Qualification complete:',sum(x['qualified'] for x in records),'/',len(records),'eligible for paid continuation. Zero model calls.',flush=True)

def execute(browser,anchors,rows,a,m):
    rec={x['anchor']:x for x in m['records'] if x['qualified']}
    selected=[x for x in anchors if x['id'] in rec]
    if a.max_anchors is not None:selected=selected[:a.max_anchors]
    assert selected,'No qualified anchors'
    plan=dict(dataset_sha256=SHA,qualification_sha256=hashlib.sha256(a.qualification.read_bytes()).hexdigest(),selected=[x['id'] for x in selected],arms=list(ARMS),seed=SEED)
    p=a.out/'run-plan.json'
    if p.exists():assert json.loads(p.read_text())==plan,'Changed run plan'
    else:save(p,plan)
    summary=[]
    def update():save(a.out/'results-summary.json',dict(plan=plan,results=summary,complete=len(summary)==len(selected)*len(ARMS) and all(r.get('deep_passed') and r.get('continuation',{}).get('valid') for r in summary)))
    for anchor in selected:
        q=rec[anchor['id']]
        for arm in arm_order(anchor['id']):
            dest=a.out/q['key']/arm;report_path=dest/'arm-report.json'
            if report_path.exists():
                r=json.loads(report_path.read_text())
                assert r.get('deep_passed') and r.get('continuation',{}).get('valid'),'Existing invalid arm: preserve it; do not silently retry'
                summary.append(r);update();continue
            if dest.exists():raise SystemExit('Unfinished arm directory exists; inspect it before retrying: '+str(dest))
            dest.mkdir(parents=True)
            def run(anc,rr,cfg,w,page,clock,d,rep):
                dry=continuation(arm,a.root,False,d)(anc,rr,cfg,w,page,clock,d,rep)
                expected=q['report']['continuation'][arm]
                assert dry['first_request_sha256']==expected['first_request_sha256'] and dry['first_request_control_sha256']==expected['first_request_control_sha256'],'Treatment differs from qualification'
                return continuation(arm,a.root,True,d)(anc,rr,cfg,w,page,clock,d,rep)
            try:r=check(browser,anchor,rows[anchor['episode']],a.root,dest,True,run)
            except Exception as ex:r={'passed':False,'deep_passed':False,'error':repr(ex)}
            r.update(anchor=anchor['id'],arm=arm,task=anchor['task'])
            save(report_path,r);summary.append(r);update()
            print(json.dumps({'anchor':anchor['id'],'arm':arm,'deep_passed':r.get('deep_passed'),'continuation':r.get('continuation'),'error':r.get('error') or r.get('provenance_error')}),flush=True)
            if not r.get('deep_passed') or not r.get('continuation',{}).get('valid'):raise SystemExit('Invalid arm; stopped; prior valid arms preserved.')
    print('Collection complete:',len(summary),'valid continuation arms.')

def main():
    p=argparse.ArgumentParser();p.add_argument('--decisions',type=Path,required=True);p.add_argument('--anchors',type=Path,required=True);p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--execute',action='store_true');p.add_argument('--qualification',type=Path);p.add_argument('--max-anchors',type=int);a=p.parse_args()
    anchors=order(select(list(csv.DictReader(a.anchors.open()))));assert len(anchors)==31
    if a.execute:
        assert a.qualification and os.environ.get('TINKER_API_KEY')
        m=json.loads(a.qualification.read_text())
        assert m['complete'] and m['dataset_sha256']==SHA and m['seed']==SEED and m['selected']==[x['id'] for x in anchors]
        assert len(m['records'])==len(anchors) and [x['anchor'] for x in m['records']]==m['selected']
        a.out.mkdir(parents=True,exist_ok=True)
    else:
        assert a.max_anchors is None,'Qualification always covers the fixed 31-anchor cohort'
        a.out.mkdir(parents=True,exist_ok=True)
        plan=dict(dataset_sha256=SHA,selected=[x['id'] for x in anchors],seed=SEED)
        qp=a.out/'qualification-plan.json'
        if qp.exists():assert json.loads(qp.read_text())==plan,'Changed qualification plan'
        else:save(qp,plan)
    rows=load_rows(a.decisions,anchors)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,args=['--no-sandbox'])
        try:
            if a.execute:execute(browser,anchors,rows,a,m)
            else:qualify(browser,anchors,rows,a)
        finally:browser.close()
if __name__=='__main__':main()
