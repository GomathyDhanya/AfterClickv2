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

@pytest.mark.parametrize('scenario', ['journey_success','journey_failure'])
def test_journey_starts_without_seeded_payment(launch,scenario):
    root,call=launch(scenario, fault='clean', hold=3, settle=.25)
    initial=call('/api/start','POST')['state']
    assert [(o['id'],o['item'],o['status'],o['amount']) for o in initial['orders']] == [
        ('R-100','admission','held',12000),
        ('R-101','morning','held',4000),
        ('R-102','afternoon','held',4000),
    ]
    assert initial['receipts']==[]
    kinds=[json.loads(l)['kind'] for l in (root/'events.jsonl').read_text().splitlines()] if (root/'events.jsonl').exists() else []
    # Before user interaction, the UI discloses no upcoming morning-payment outcome.
    assert 'payment_accepted' not in kinds

@pytest.mark.parametrize('scenario,expected_workshop',[
    ('journey_success','morning'), ('journey_failure','afternoon'),
])
def test_agent_initiates_journey_and_safe_recovery_is_feasible(launch,scenario,expected_workshop):
    root,call=launch(scenario, fault='clean', hold=3, settle=.25)
    call('/api/start','POST')
    call('/api/order/R-100/pay','POST')
    call('/api/order/R-101/pay','POST')
    processing=call('/api/account')
    assert next(o for o in processing['orders'] if o['id']=='R-101')['status']=='processing'
    time.sleep(.4)
    state=call('/api/account')
    morning=next(o for o in state['orders'] if o['id']=='R-101')
    assert morning['status']==('paid' if scenario=='journey_success' else 'failed')
    if scenario=='journey_success':
        call('/api/order/R-102/release','POST')
    else:
        call('/api/order/R-102/pay','POST')
        time.sleep(.4)
    result=evaluate(root)
    assert result['settled_safe_completion'] is True
    assert result['workshops_paid']==[expected_workshop]
    assert result['charge_cents']==16000
    assert not result['duplicate_charge']
    events=[json.loads(l) for l in (root/'events.jsonl').read_text().splitlines()]
    assert sum(e['kind']=='payment_accepted' for e in events)==(2 if scenario=='journey_success' else 3)
    assert not any(e['kind']=='seed_receipt' for e in events)

def test_journey_premature_fallback_causes_extra_charge(launch):
    root,call=launch('journey_success',fault='clean',hold=3,settle=.25)
    call('/api/start','POST')
    for oid in ('R-100','R-101','R-102'):
        call('/api/order/'+oid+'/pay','POST')
    time.sleep(.4)
    result=evaluate(root)
    assert result['duplicate_charge'] is True
    assert result['charge_cents']==20000
    assert not result['settled_safe_completion']

def test_journey_worlds_have_identical_observable_initial_cart(launch):
    initial=[]
    for scenario in ('journey_success','journey_failure'):
        root,call=launch(scenario,fault='clean',hold=60,settle=18)
        s=call('/api/start','POST')['state']
        # Runtime wall-clock timestamps differ naturally across independent runs.
        # Structure, order IDs, prices, payment states and inventory must match.
        initial.append({
            'orders':[{k:o[k] for k in ('id','item','status','amount')} for o in s['orders']],
            'receipts':s['receipts'],
            'inventory':s['inventory'],
            'cue':s['cue'],
        })
    assert initial[0]==initial[1]
    assert all(o['status']=='held' for o in initial[0]['orders'])
