"""Inference preflight and explicit task-run validity classification.

The preflight is intentionally outside the application/browser experiment clock.
A text completion tests proxy availability but does not prove vision quality.
Do not silently retry a request after a task has begun: a retry consumes real
reservation time, and the run would be infrastructure-affected.
"""
import datetime
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

RETRYABLE_HTTP={408,429,500,502,503,504}

def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='milliseconds')

def prewarm(endpoint, model, api_key='', timeout_seconds=360.0, interval_seconds=6.0,
            opener=urllib.request.urlopen, sleep=time.sleep, monotonic=time.monotonic):
    """Return an auditable preflight result. No application world is initialized."""
    start=monotonic(); deadline=start+max(0.,float(timeout_seconds)); attempts=[]
    payload={'model':model,'messages':[{'role':'user','content':'Reply READY.'}],
             'max_tokens':32,'reasoning_effort':'none','temperature':0,'stream':False}
    data=json.dumps(payload).encode()
    while True:
        now=monotonic()
        if attempts and now>=deadline:break
        req=urllib.request.Request(endpoint,data=data,
             headers={'Content-Type':'application/json',
                     **({'Authorization':'Bearer '+api_key} if api_key else {})},method='POST')
        row={'at_utc':utc_now(),'elapsed_seconds':round(now-start,3)}
        try:
            remaining=max(.1, deadline-now)
            with opener(req, timeout=min(25.,remaining)) as response:
                result=json.load(response)
            choice=(result.get('choices') or [{}])[0]
            msg=(choice.get('message') or {}).get('content')
            row['http_status']=200
            row['ready']=bool(isinstance(msg,str) and msg.strip())
            if not row['ready']:row['reason']='empty_model_content'
        except urllib.error.HTTPError as e:
            row['http_status']=e.code
            row['ready']=False
            row['reason']=e.read(300).decode('utf-8',errors='replace')
        except Exception as e:
            row['ready']=False
            row['reason']=f'{type(e).__name__}: {str(e)[:240]}'
        attempts.append(row)
        if row['ready'] or (row.get('http_status') not in RETRYABLE_HTTP and row.get('http_status') is not None):break
        if monotonic()>=deadline:break
        sleep(min(max(.1,float(interval_seconds)),max(0,deadline-monotonic())))
    return {'ready':bool(attempts and attempts[-1]['ready']),
            'started_utc':attempts[0]['at_utc'] if attempts else utc_now(),
            'elapsed_seconds':round(monotonic()-start,3),
            'attempts':attempts,'phase':'before_application_initialization',
            'prewarm_does_not_verify_vision':True}

def assess_trial(root, policy):
    """State outcome is deliberately separate from agent-trial validity."""
    events_path=Path(root)/'browser_events.jsonl'
    entries=[]
    if events_path.exists():
        entries=[json.loads(x) for x in events_path.read_text().splitlines() if x.strip()]
    kinds=[e.get('kind') for e in entries]
    model_ends=kinds.count('model_end')
    actions=[e for e in entries if e.get('kind')=='action_end']
    finish_actions=[e for e in entries if e.get('kind')=='action_start' and (e.get('action') or {}).get('action')=='finish']
    infra_errors=[e for e in entries if e.get('kind') in ('model_http_error','model_transport_error')]
    protocol_errors=[e for e in entries if e.get('kind')=='model_format_error']
    if policy!='model':status='reference_policy';valid=False
    elif infra_errors:status='infrastructure_invalid';valid=False
    elif protocol_errors:status='protocol_invalid';valid=False
    elif model_ends==0:status='no_model_response';valid=False
    elif 'repeated_noop_action' in kinds:status='repeated_noop_action';valid=True
    elif 'repeated_noop_click' in kinds:status='repeated_noop_click';valid=True
    else:status='model_executed';valid=True
    return {'status':status,'valid_model_trial':valid,'model_responses':model_ends,
            'browser_actions_executed':len(actions),
            'model_finish_action':bool(finish_actions),
            'inference_error_count':len(infra_errors),
            'model_format_error_count':len(protocol_errors),
            'repeated_noop_click': 'repeated_noop_click' in kinds,
            'repeated_noop_action': 'repeated_noop_action' in kinds,
            'note':'State success is separate from model trial validity; seed/background settlement does not establish agent competence.'}
