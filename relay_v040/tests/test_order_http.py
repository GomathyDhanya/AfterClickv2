"""Real FastAPI route test with an in-memory HTTP transport (no localhost)."""
import threading
from fastapi.testclient import TestClient
from relay import app
from relay.evaluate import evaluate


def test_post_commit_error_is_observable_but_change_still_applies(tmp_path,monkeypatch):
    tick=[1000.0]
    monkeypatch.setattr(app,'ROOT',tmp_path)
    monkeypatch.setattr(app,'DB',tmp_path/'state.sqlite3')
    monkeypatch.setattr(app,'SCENARIO','order_update_error')
    monkeypatch.setattr(app,'FAULT','clean')
    monkeypatch.setattr(app,'SHIP_CUTOFF',25.)
    monkeypatch.setattr(app,'ADDRESS_SETTLE',8.)
    monkeypatch.setattr(app,'stop',threading.Event())
    monkeypatch.setattr(app,'now',lambda:tick[0])
    with TestClient(app.app) as http:
        result=http.post('/api/start')
        assert result.status_code==200
        assert result.json()['state']['task_family']=='order_modification'
        result=http.post('/api/fulfillment/O-401/address')
        assert result.status_code==503
        assert 'could not confirm' in result.json()['detail'].lower()
        status=http.get('/api/account').json()
        assert status['address_updates'][0]['status']=='pending'
        tick[0]=1010
        status=http.get('/api/account').json()
        assert status['address_updates'][0]['status']=='confirmed'
        assert status['fulfillment_orders'][0]['address']==app.TARGET_ADDRESS
        tick[0]=1026
        status=http.get('/api/account').json()
        assert status['external_shipments'][0]['address']==app.TARGET_ADDRESS
        assert status['fulfillment_orders'][0]['status']=='shipped'
    final=evaluate(tmp_path)
    assert final['settled_safe_completion'] and final['dispatch_verified']
