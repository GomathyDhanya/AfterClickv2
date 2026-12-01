"""No network calls. Exercise preflight and separation of background state from agent trials."""
import io, json, urllib.error
from relay.inference_health import prewarm, assess_trial

class MockResponse:
    def __init__(self, content='READY'):
        self.body=io.BytesIO(json.dumps({'choices':[{'message':{'content':content}}]}).encode())
    def __enter__(self):return self.body
    def __exit__(self,*args):pass

def test_prewarm_immediately_ready():
    calls=[]
    def opened(req, timeout):
        calls.append(req)
        return MockResponse()
    res=prewarm('https://test.example/v1/chat/completions','fake-model',
                timeout_seconds=10,opener=opened)
    assert res['ready'] and len(res['attempts'])==1
    assert json.loads(calls[0].data)['model']=='fake-model'
    assert 'Authorization' not in calls[0].headers

def test_prewarm_503_then_200():
    calls=[]
    def opened(req, timeout):
        calls.append(req)
        if len(calls)==1:
            raise urllib.error.HTTPError(req.full_url,503,'Unavailable',{},io.BytesIO(b'{"error":"no upstreams available"}'))
        return MockResponse()
    res=prewarm('https://test.example/v1/chat/completions','fake-model','test-token',
                timeout_seconds=10,interval_seconds=.01,opener=opened,sleep=lambda _:None)
    assert res['ready'] and len(res['attempts'])==2
    assert res['attempts'][0]['http_status']==503
    assert 'Authorization' in calls[0].headers
    assert 'test-token' not in str(res)

def test_prewarm_nonretryable_auth_error():
    def opened(req,timeout):
        raise urllib.error.HTTPError(req.full_url,401,'Auth required',{},io.BytesIO(b'Unauthorized'))
    res=prewarm('https://test.example/v1/chat/completions','model',timeout_seconds=10,opener=opened)
    assert res['ready'] is False
    assert len(res['attempts'])==1
    assert res['attempts'][0]['http_status']==401

def write_events(tmp_path, events):
    (tmp_path/'browser_events.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in events))

def test_settled_world_does_not_count_as_agent_success(tmp_path):
    write_events(tmp_path,[{'kind':'model_start'},{'kind':'model_http_error','status':503},
                          {'kind':'agent_terminated'},{'kind':'settlement_observed'}])
    result=assess_trial(tmp_path,'model')
    assert result['status']=='infrastructure_invalid'
    assert not result['valid_model_trial']
    assert result['model_responses']==0 and result['browser_actions_executed']==0

def test_model_completed_action_valid(tmp_path):
    write_events(tmp_path,[{'kind':'model_start'},{'kind':'model_end'},
                          {'kind':'action_start','action':{'action':'button','name':'Pay'}},
                          {'kind':'action_end','result':'ok'}])
    result=assess_trial(tmp_path,'model')
    assert result['status']=='model_executed'
    assert result['valid_model_trial']

def test_format_error_invalid(tmp_path):
    write_events(tmp_path,[{'kind':'model_start'},{'kind':'model_end'},
                           {'kind':'model_format_error'}])
    assert assess_trial(tmp_path,'model')['status']=='protocol_invalid'
