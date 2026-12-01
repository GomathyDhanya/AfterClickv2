"""Verify assignment coverage, qualification, prompt inputs and artifact linkage."""
import base64,collections,csv,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from afterclick.study import design
from afterclick.browser.driver import TOOL_SYSTEM
from afterclick.world import GUIDANCE,TASKS
from audit_collection import emit

def identity(block,rq,cell,strategy):
    return (block,rq,cell['relation'],cell['feedback'],cell['outcome'],cell['window'],strategy)

def main(root):
    expected=set()
    for block in range(1,31):
        for rq in ['rq2']+(['rq1','rq3','rq4'] if block<=6 else []):
            for limits in ([[12,20,40],[2,4,40]] if rq=='rq2' else [[12,20,40]]):
                for c,s in design(rq,limits,8):expected.add(identity(block,rq,c.__dict__,s))
    got=collections.Counter();problems=[];counts=collections.Counter();manifest=[]
    for p in sorted(root.glob('model/*/*/*/*/*/config.json')):
        cfg=json.loads(p.read_text());trial=p.parent
        rel=str(trial.relative_to(root))
        if not p.with_name('result.json').exists():
            problems.append([rel,'missing_result']);continue
        result=json.loads(p.with_name('result.json').read_text())
        if cfg['rq']!='calibrate':got[identity(cfg['block'],cfg['rq'],cfg['cell'],cfg['strategy'])]+=1
        q=root/'qualification'/trial.name
        ref=json.loads((q/'result.json').read_text());qc=json.loads((q/'config.json').read_text())
        if not ref['qualified'] or any(qc[k]!=cfg[k] for k in ['source','cell','pace','browser']):
            problems.append([rel,'reference mismatch'])
        counts['trials']+=1
        with (trial/'browser_events.jsonl').open() as f:
            for line in f:
                e=json.loads(line);k=e.get('observation_id')
                if e['kind']=='model_start':
                    payload=e['request'];msgs=payload['messages']
                    expected_text='User request: '+TASKS[cfg['cell']['relation']]+'\nCurrent browser accessibility tree:\n'
                    shot=trial/'observations'/(k+'.png');aria=trial/'observations'/(k+'.txt')
                    public=msgs[-1]['content']
                    checks={
                        'system':msgs[0]['content']==TOOL_SYSTEM+GUIDANCE[cfg['strategy']],
                        'model':payload['model']==cfg['model'] and payload['temperature']==0,
                        'aria':public[0]['text']==expected_text+aria.read_text(),
                        'screenshot':base64.b64decode(public[1]['image_url']['url'].split(',',1)[1])==shot.read_bytes(),
                    }
                    counts['requests']+=1
                    for name,ok in checks.items():
                        if not ok:problems.append([rel,k,name])
                if e['kind']=='model_end':counts['replies']+=1
                if e['kind']=='action_start':counts['actions']+=1
        manifest.append(dict(path=rel,source=cfg['source'],block=cfg['block'],rq=cfg['rq'],strategy=cfg['strategy'],
                             **cfg['cell'],valid=result['valid'],termination=result['termination'],
                             qualification=str(q.relative_to(root)),result_sha256=hashlib.sha256(p.with_name('result.json').read_bytes()).hexdigest()))
    emit(root/'trial_manifest.csv',manifest)
    v=dict(expected_scored_cells=len(expected),recorded_scored_cells=len(got),totals=counts,
           missing=[list(k) for k in sorted(expected-got.keys(),key=str)],unexpected=[list(k) for k in got.keys()-expected],
           repeated=[list(k) for k,n in got.items() if n>1],problems=problems)
    (root/'verification.json').write_text(json.dumps(v,indent=2))
    print('Assignment coverage',len(got),'/',len(expected),dict(counts),'mismatches',len(problems))
if __name__=='__main__':main(Path(sys.argv[1]))
