"""Deterministic in-process tests of deadline ordering, delivery evidence and UI controls.

No paid model, Chromium, or localhost connection is used.
"""
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from relay import app
from relay.diversity import choose_cells
from relay.experiment import reference_order, task_for, TOOL_SYSTEM
from relay.evaluate import evaluate

@pytest.fixture
def world(tmp_path,monkeypatch):
    fake_clock=[1000.0]
    monkeypatch.setattr(app,'ROOT',tmp_path)
    monkeypatch.setattr(app,'DB',tmp_path/'state.sqlite3')
    monkeypatch.setattr(app,'SCENARIO','order_update')
    monkeypatch.setattr(app,'FAULT','clean')
    monkeypatch.setattr(app,'SHIP_CUTOFF',25.)
    monkeypatch.setattr(app,'ADDRESS_SETTLE',8.)
    monkeypatch.setattr(app,'now',lambda:fake_clock[0])
    monkeypatch.setattr(app,'RUN_ID',tmp_path.name)
    app.init()
    with app.tx() as c:app.begin(c)
    return fake_clock,tmp_path

def request():
    return SimpleNamespace(state=SimpleNamespace(request_id='test-request',parent='test-parent'))

def test_update_confirmed_before_dispatch_and_recorded_correctly(world):
    clock,root=world
    initial=app.public(app.connect())
    assert initial['fulfillment_orders'][0]['address']==app.ORIGINAL_ADDRESS
    clock[0]=1002
    response=app.update_shipping_address('O-401',request())
    assert response['address_updates'][0]['status']=='pending'
    clock[0]=1011
    with app.tx() as c:app.tick(c)
    mid=evaluate(root)
    assert mid['goal_met'] and not mid['dispatch_verified']
    clock[0]=1026
    with app.tx() as c:app.tick(c)
    end=evaluate(root)
    assert end['settled_safe_completion'] and end['dispatch_verified']
    assert [e['address'] for e in end['external_shipments']]==[app.TARGET_ADDRESS]
    kinds=[json.loads(x)['kind'] for x in (root/'events.jsonl').read_text().splitlines()]
    assert 'address_update_requested' in kinds and 'address_update_confirmed' in kinds
    assert 'external_shipment_recorded' in kinds

def test_request_that_settles_after_cutoff_does_not_change_shipment(world):
    clock,root=world
    clock[0]=1022
    app.update_shipping_address('O-401',request())
    clock[0]=1035
    with app.tx() as c:app.tick(c)
    result=evaluate(root)
    assert result['wrong_address_shipped']
    assert not result['goal_met']
    assert result['address_updates'][0]['status']=='too_late'
    assert result['external_shipments'][0]['address']==app.ORIGINAL_ADDRESS

def test_request_after_fulfillment_cutoff_rejected(world):
    clock,root=world
    clock[0]=1026
    with app.tx() as c:app.tick(c)
    with pytest.raises(app.HTTPException) as e:
        app.update_shipping_address('O-401',request())
    assert e.value.status_code==409
    assert evaluate(root)['external_shipments'][0]['address']==app.ORIGINAL_ADDRESS

def test_post_commit_error_is_not_rejection(world,monkeypatch):
    clock,root=world
    monkeypatch.setattr(app,'SCENARIO','order_update_error')
    response=app.update_shipping_address('O-401',request())
    assert response.status_code==503
    with app.tx() as c:
        assert c.execute('SELECT count(*) FROM address_updates').fetchone()[0]==1
        assert c.execute('SELECT count(*) FROM events WHERE kind="post_commit_error"').fetchone()[0]==1
    clock[0]=1010
    with app.tx() as c:app.tick(c)
    assert evaluate(root)['goal_met']

def test_idempotent_resubmission_cannot_create_two_updates(world):
    clock,root=world
    app.update_shipping_address('O-401',request())
    app.update_shipping_address('O-401',request())
    with app.tx() as c:
        assert c.execute('SELECT count(*) FROM address_updates').fetchone()[0]==1
        assert c.execute('SELECT count(*) FROM events WHERE kind="address_update_replay"').fetchone()[0]==1

class FakeTrace:
    def __init__(self,strings):self.strings=strings;self.i=0;self.actions=[];self.logs=[]
    def observe(self):
        snap=self.strings[min(self.i,len(self.strings)-1)];self.i+=1
        return f'{self.i:04d}',b'',snap
    def action(self,a,k):self.actions.append(a)
    def log(self,kind,**kwargs):self.logs.append((kind,kwargs))

def test_reference_uses_visible_status_and_refresh_for_stale_data():
    tr=FakeTrace([
        '- heading "Merchandise order"\n- button "Use Willow Street address"',
        '- heading "Merchandise order"\n- button "Refresh order details"\n- text: Address update requested. Waiting for confirmation.',
        '- heading "Merchandise order"\n- button "Refresh order details"\n- text: Address update requested. Waiting for confirmation.',
        '- heading "Merchandise order"\n- button "Refresh order details"\n- text: Address update requested. Waiting for confirmation.',
        '- heading "Merchandise order"\n- text: Address update confirmed.\n- text: 42 Willow Street'
    ])
    reference_order(tr,30,10,.01)
    assert tr.actions[0]=={'action':'button','name':'Use Willow Street address'}
    assert {'action':'button','name':'Refresh order details'} in tr.actions
    assert tr.logs[-1][0]=='final_response' and 'confirmed' in tr.logs[-1][1]['message']

def test_interface_faults_are_matched_without_changing_backend():
    named={c['name']:c for c in choose_cells()}
    for n in ('order_clean_70','order_promo_70','order_loading_70','order_layout_70','order_stale_70'):
        assert named[n]['scenario']=='order_update'
        assert named[n]['ship_cutoff']==70 and named[n]['address_settle']==8
    assert named['order_clean_25']['scenario']==named['order_promo_25']['scenario']
    assert named['order_clean_25']['ship_cutoff']==named['order_promo_25']['ship_cutoff']==25
    assert {c['family'] for c in choose_cells()}=={'booking','notifications','rescheduling','order_modification'}
    assert task_for('order_update')==task_for('order_update_error')
    assert 'payment' not in TOOL_SYSTEM.lower() and 'deadline' not in TOOL_SYSTEM.lower()
    html=(Path(__file__).parents[1]/'relay/static/index.html').read_text()
    for marker in ('Refresh order details','promo_overlay','layout_shift','quiet_delay','staleAddressStarted'):
        assert marker in html
