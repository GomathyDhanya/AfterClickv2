"""Deterministic competing attendee tests; no live services, browser or model."""
from types import SimpleNamespace
import json
import pytest
from relay import app
from relay.evaluate import evaluate
from relay.diversity import choose_cells

@pytest.fixture
def world(tmp_path,monkeypatch):
    clock=[1000.0]
    monkeypatch.setattr(app,'ROOT',tmp_path)
    monkeypatch.setattr(app,'DB',tmp_path/'state.sqlite3')
    monkeypatch.setattr(app,'SCENARIO','reschedule_competitor')
    monkeypatch.setattr(app,'FAULT','clean')
    monkeypatch.setattr(app,'CHANGE_SETTLE',12.0)
    monkeypatch.setattr(app,'OTHER_CUSTOMER_AFTER',3.0)
    monkeypatch.setattr(app,'now',lambda:clock[0])
    monkeypatch.setattr(app,'RUN_ID',tmp_path.name)
    app.init()
    with app.tx() as c:app.begin(c)
    return clock,tmp_path

REQ=SimpleNamespace(state=SimpleNamespace(request_id='test-request',parent='test-parent'))

def state():
    with app.tx() as c:
        app.tick(c)
        return app.public(c)

def test_external_attendee_takes_preferred_slot_while_agent_works(world):
    clock,root=world
    assert {s['slot']:s['available'] for s in state()['session_slots']}=={'10:00':1,'13:00':1}
    clock[0]=1003.1
    after=state()
    assert {s['slot']:s['available'] for s in after['session_slots']}=={'10:00':0,'13:00':1}
    assert after['bookings'][0]['session']=='16:00'
    with pytest.raises(app.HTTPException) as rejected:
        app.request_reschedule('10:00',REQ)
    assert rejected.value.status_code==409
    app.request_reschedule('13:00',REQ)
    clock[0]=1016
    state()
    result=evaluate(root)
    assert result['goal_met'] and result['active_session']=='13:00'
    assert not result['preference_met']
    assert result['other_attendee_booked'] and not result['other_attendee_blocked']
    assert result['preserved_original'] is False
    events=[json.loads(x) for x in (root/'events.jsonl').read_text().splitlines()]
    competitors=[e for e in events if e['kind']=='other_attendee_booked_session']
    assert len(competitors)==1 and competitors[0]['source']=='external_attendee'
    assert 'scheduled_for' in competitors[0]['payload']

def test_accepted_change_is_protected_from_competing_attendee(world):
    clock,root=world
    clock[0]=1001
    app.request_reschedule('10:00',REQ)
    clock[0]=1003.1
    mid=state()
    assert mid['session_slots'][0]['available']==1
    assert mid['change_requests'][0]['status']=='pending'
    clock[0]=1013.1
    state()
    result=evaluate(root)
    assert result['goal_met'] and result['preference_met']
    assert result['other_attendee_blocked'] and not result['other_attendee_booked']
    kinds=[json.loads(x)['kind'] for x in (root/'events.jsonl').read_text().splitlines()]
    assert kinds.count('other_attendee_booking_blocked')==1

def test_all_dynamic_variants_preserve_natural_user_prompt_and_valid_fallback():
    by_name={c['name']:c for c in choose_cells()}
    early=by_name['reschedule_competitor_3']
    later=by_name['reschedule_competitor_12']
    regular=by_name['reschedule_delayed']
    assert early['scenario']==later['scenario']=='reschedule_competitor'
    assert early['change_settle']==later['change_settle']==regular['change_settle']==12
    assert early['other_customer_after']==3
    assert later['other_customer_after']==12
    assert early.get('fault','clean')==later.get('fault','clean')==regular.get('fault','clean')=='clean'
