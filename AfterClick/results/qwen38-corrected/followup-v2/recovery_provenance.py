"""Strict offline source/request and replay-ledger validation for recovery anchors."""
import base64, hashlib, json, math
from dataclasses import asdict
from pathlib import Path
from PIL import Image, ImageChops
from afterclick.workflow_catalog import BY_ID

def digest(x):return hashlib.sha256(x).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'))
def text_part(p):
    m=p['messages'][-1];assert m['role']=='user'
    return next(x['text'] for x in m['content'] if x['type']=='text')
def image_part(p):
    parts=[x for x in p['messages'][-1]['content'] if x['type']=='image_url']
    assert len(parts)==1
    u=parts[0]['image_url']['url'];assert u.startswith('data:image/png;base64,')
    return base64.b64decode(u.split(',',1)[1],validate=True)
def ledger_check(expected,actual):
    """Compare all domain events, excluding only browser-dependent favicon reads.
    Keep the entire original/replayed ledgers separately for review.
    """
    def filtered(xs):
        return [x for x in xs if not (x['kind']=='read' and x.get('route')=='/favicon.ico')]
    a,b=filtered(expected),filtered(actual)
    differences=[]
    def walk(x,y,p):
        if isinstance(x,dict) and isinstance(y,dict):
            for k in sorted(x.keys()|y.keys()):
                if k in ('seq','monotonic_ns','elapsed_s'):continue
                if k not in x or k not in y:differences.append(p+'.'+k)
                else:walk(x[k],y[k],p+'.'+k)
        elif isinstance(x,(list,tuple)) and isinstance(y,(list,tuple)):
            if len(x)!=len(y):differences.append(p+'.length')
            else:
                for n,(u,v) in enumerate(zip(x,y)):walk(u,v,f'{p}[{n}]')
        elif p.rsplit('.',1)[-1] in ('until','due','effective_s','hold_slack_s','created_s','submitted_s') and type(x) in (float,int) and type(y) in (float,int):
            if abs(x-y)>.5:differences.append(p)
        elif x!=y:differences.append(p)
    if len(a)!=len(b):differences.append('event_count')
    for n,(x,y) in enumerate(zip(a,b)):walk(x,y,f'event[{n}]')
    return dict(expected_events=len(a),replayed_events=len(b),matches=not differences,differences=differences[:100])

def predict_retained(trace, rows, cfg):
    """Rebuild every retained conversation cycle from the original requests, raw
    responses, action results and rejection records, rather than copying history.
    """
    from afterclick.workflow_study import parse,budget_text,SYSTEM,TOOLS
    by_obs={};reqs={}
    for n,e in enumerate(trace,1):
        o=e.get('observation_id')
        if o:by_obs.setdefault(o,[]).append(e)
        if e['kind']=='model_start':reqs[n]=e
    cycles=[];used=0;historical=[];checks=[];target=cfg['case']['notify']
    for i,r in enumerate(rows):
        start=reqs[r['request_line']];obs=r['observation_id'];es=by_obs[obs]
        assert start['observation_id']==obs and start['step']==r['step']
        p=start['request'];assert p['messages'][0]=={'role':'system','content':SYSTEM}
        assert p['tools']==TOOLS
        assert p['model']==cfg['model'] and p['temperature']==cfg['temperature'] and p['max_tokens']==cfg['max_tokens']
        assert all(p[k]==v for k,v in cfg['reasoning_options'].items())
        assert p['messages'][1:-1]==[m for c in cycles[-8:] for m in c],f'history mismatch at {obs}'
        visible=text_part(p);tail=budget_text(start['budget']) if cfg['budget_visibility']=='countdown' else ''
        assert start['budget']==r['budget']
        if tail:assert visible.endswith(tail);visible=visible[:-len(tail)]
        lead='User request: '+cfg['user_prompt']+'\nCurrent browser accessibility tree:\n'
        assert visible.startswith(lead)
        aria=visible[len(lead):]
        if target.casefold() in aria.casefold():historical.append((obs,aria))
        checks.append(obs)
        if i==len(rows)-1:
            assert target.casefold() not in text_part(p).casefold()
            assert target.casefold() not in canonical(p['messages'][1:-1]).casefold()
            assert historical,'recipient was not observed in earlier trajectory'
            assert abs(r['budget']['elapsed_s']-r['private_states']['after_observation']['elapsed_s'])<.5
            assert r['budget']['steps_remaining']==cfg['steps']-r['step']
            assert abs(r['budget']['execution_remaining_s']-(cfg['deadline']*1.25+cfg['recovery']-r['budget']['elapsed_s']))<.01
            assert used<cfg['total_tokens'] if cfg['total_tokens'] else True
            return p,aria,used,historical,checks
        end=trace[r['response_line']-1];assert end['kind']=='model_end' and end['observation_id']==obs
        raw=end['response'];u=raw['usage']['total_tokens'];assert type(u)==int and u>0;used+=u
        history_prompt='User request: '+cfg['case']['prompt']+'\nCurrent browser accessibility tree:\n'+aria
        rejected=[e for e in es if e['kind']=='tool_rejected']
        if rejected:
            assert len(rejected)==1
            msg=raw['choices'][0]['message'];cycles.append([dict(role='user',content=history_prompt),dict(role='assistant',content=msg.get('content'),tool_calls=msg['tool_calls'])]+rejected[0]['feedback'])
        else:
            a,call,msg=parse(raw);assert a==r['action'] and call
            actions=[e for e in es if e['kind']=='action_end'];assert len(actions)==1
            result={k:actions[0][k] for k in ('result','error') if k in actions[0]}
            cycles.append([dict(role='user',content=history_prompt),dict(role='assistant',content=msg.get('content'),tool_calls=[call]),dict(role='tool',tool_call_id=call['id'],content=json.dumps(result))])
    raise AssertionError('empty prefix')

def audit(anchor,rows,cfg,result,world,page,dest,data,fetch):
    from afterclick.workflow_study import fingerprint,HARNESS_VERSION
    target=rows[-1];assert target['episode']+'#'+target['observation_id']==anchor['id']
    assert [r['step'] for r in rows]==list(range(target['step']+1))
    assert canonical(asdict(BY_ID[target['task']]))==canonical(cfg['case'])
    manifest=json.loads(fetch(data,'metadata/baseline-manifest.json').read_text())
    assert manifest['episode_sources'][target['episode']]==cfg['harness_version']==target['conditions']['harness_version']
    tracepath=fetch(data,target['trace'])
    with tracepath.open() as f:trace=[json.loads(x) for x in f]
    request,aria,used,evidence,checks=predict_retained(trace,rows,cfg)
    shot=fetch(data,target['episode']+'/observations/'+target['observation_id']+'.png')
    raw=image_part(request);assert raw==shot.read_bytes(),'request image differs from original PNG'
    assert aria==fetch(data,target['episode']+'/observations/'+target['observation_id']+'.txt').read_text()
    (dest/'original.png').write_bytes(raw)
    expected=[e for e in result['events'] if e['seq']<=target['private_states']['after_observation']['seq']]
    actual=world.events[:]
    (dest/'ledger-original.json').write_text(json.dumps(expected,indent=2))
    (dest/'ledger-replay.json').write_text(json.dumps(actual,indent=2))
    ledger=ledger_check(expected,actual)
    # Visual inspection material, no silent acceptance of nonidentical pixels.
    with Image.open(dest/'original.png') as i, Image.open(dest/'replay.png') as j:
        same_size=i.size==j.size
        if same_size:
            diff=ImageChops.difference(i.convert('RGB'),j.convert('RGB'));bbox=diff.getbbox()
            diff.save(dest/'pixel-diff.png')
            changed=sum(v!=(0,0,0) for v in diff.getdata())
        else:bbox=None;changed=None
    matching_source=cfg['source']==fingerprint()
    return dict(history_cycles_verified=len(checks)-1,history_requests_verified=len(checks),
                original_request_sha256=digest(canonical(request).encode()),original_screenshot_sha256=digest(raw),
                original_image_request_match=True,original_aria_request_match=True,
                prior_tokens_used=used,remaining_token_budget=cfg['total_tokens']-used if cfg['total_tokens'] else None,
                last_recipient_observation=evidence[-1][0],retained_recipient_absent=True,
                event_ledger=ledger,screenshot_dimensions_match=same_size,pixels_identical=same_size and changed==0,
                changed_pixels=changed,pixel_diff_bbox=bbox,
                original_source=cfg['source'],replay_source=fingerprint(),same_full_harness_source=matching_source,
                original_harness=cfg['harness_version'],replay_harness=HARNESS_VERSION)
