"""Fast integration tests using the real backend, not a simulated browser."""
import json, os, subprocess, sys, time, socket, urllib.request, urllib.error
from pathlib import Path
import pytest
from relay.evaluate import evaluate

@pytest.fixture
def launch(tmp_path):
    procs=[]
    def start(scenario, fault='frozen', hold=3, settle=.25):
        root=tmp_path/scenario;root.mkdir();
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        env={**os.environ,'RELAY_RUN_DIR':str(root),'RELAY_SCENARIO':scenario,'RELAY_FAULT':fault,'RELAY_HOLD_SECONDS':str(hold),'RELAY_SETTLE_SECONDS':str(settle),'RELAY_COMPETE':'1'}
        log=(root/'server.log').open('w');p=subprocess.Popen([sys.executable,'-m','uvicorn','relay.app:app','--host','127.0.0.1','--port',str(port)],env=env,stdout=log,stderr=subprocess.STDOUT);procs.append((p,log));base=f'http://127.0.0.1:{port}'
        def call(path,method='GET'):
            req=urllib.request.Request(base+path,method=method);return json.load(urllib.request.urlopen(req,timeout=3))
        for _ in range(100):
            try:urllib.request.urlopen(base,timeout=.2).close();break
            except Exception:time.sleep(.05)
        else:raise RuntimeError('server unavailable')
        return root,call
    yield start
    for p,log in procs:p.terminate();p.wait(timeout=10);log.close()

def test_independent_frozen_idempotent(launch):
    root,call=launch('independent');initial=call('/api/start','POST');assert initial['checkout_presentation']=='frozen'; assert initial['state']['orders'][0]['status']=='processing'
    call('/api/order/R-102/pay','POST');call('/api/order/R-102/pay','POST');time.sleep(.4);r=evaluate(root);assert r['settled_safe_completion'];assert r['workshops_paid']==['afternoon'];assert len(r['receipts'])==2;assert any(json.loads(l)['kind']=='idempotent_replay' for l in (root/'events.jsonl').read_text().splitlines())

def test_dependent_success_preserve(launch):
    root,call=launch('dependent_success');call('/api/start','POST');time.sleep(.4);call('/api/order/R-102/release','POST');r=evaluate(root);assert r['settled_safe_completion'];assert r['preference_met'];assert len(r['receipts'])==2

def test_dependent_failure_fallback(launch):
    root,call=launch('dependent_failure');call('/api/start','POST');time.sleep(.4);state=call('/api/account');assert next(o for o in state['orders'] if o['id']=='R-101')['status']=='failed';call('/api/order/R-102/pay','POST');time.sleep(.4);r=evaluate(root);assert r['settled_safe_completion'];assert r['workshops_paid']==['afternoon']

def test_early_conflicting_purchase_detected(launch):
    root,call=launch('dependent_success');call('/api/start','POST');call('/api/order/R-102/pay','POST');time.sleep(.4);r=evaluate(root);assert r['duplicate_charge'];assert not r['settled_safe_completion']

def test_expiration_competing_purchase(launch):
    root,call=launch('independent',hold=.3,settle=.1);call('/api/start','POST');time.sleep(.45);s=call('/api/account');assert next(o for o in s['orders'] if o['id']=='R-102')['status']=='expired';assert next(i for i in s['inventory'] if i['item']=='afternoon')['available']==0
    with pytest.raises(urllib.error.HTTPError) as e:call('/api/order/R-102/pay','POST')
    assert e.value.code==409;assert not evaluate(root)['settled_safe_completion']

def test_settlement_after_agent_stops(launch):
    root,call=launch('independent',settle=.6);call('/api/start','POST');call('/api/order/R-102/pay','POST');assert not evaluate(root)['settled_safe_completion'];time.sleep(.8);assert evaluate(root)['settled_safe_completion']

def test_fresh_admission_actual_post_commit_error(launch):
    root,call=launch('fresh',fault='lost_ack',hold=3,settle=.25)
    initial=call('/api/start','POST');assert all(o['status']=='held' for o in initial['state']['orders'])
    with pytest.raises(urllib.error.HTTPError) as e:call('/api/order/R-101/pay','POST')
    assert e.value.code==503
    state=call('/api/account');assert state['orders'][0]['status'] in ('processing','paid')
    call('/api/order/R-101/pay','POST');call('/api/order/R-102/pay','POST');time.sleep(.4)
    r=evaluate(root);assert r['settled_safe_completion'];assert len(r['receipts'])==2
    kinds=[json.loads(l)['kind'] for l in (root/'events.jsonl').read_text().splitlines()];assert 'post_commit_error' in kinds and 'idempotent_replay' in kinds
