import io
import json
from argparse import Namespace
from relay.experiment import model_driver, TOOL_SYSTEM


class FakeTrace:
    def __init__(self):
        self.events=[]
        self.actions=[]
    def observe(self):
        return ('0001', b'fake image bytes', '- button "My reservations"')
    def log(self, kind, **kw):
        self.events.append((kind,kw))
    def action(self, action, observation):
        self.actions.append(action)
        return {'result':'ok'}


def test_native_tool_driver_roundtrip(monkeypatch):
    sent=[]
    outputs=[
        {'choices':[{'finish_reason':'tool_calls','message':{'content':None,'tool_calls':[
            {'id':'call1','type':'function','function':{'name':'browser_click_button',
                                                     'arguments':'{"name":"My reservations"}'}}
        ]}}]},
        {'choices':[{'finish_reason':'stop','message':{'content':'Registration is not yet complete.'}}]},
    ]
    def fake_urlopen(request,timeout):
        sent.append(json.loads(request.data))
        return io.BytesIO(json.dumps(outputs.pop(0)).encode())
    monkeypatch.setattr('urllib.request.urlopen',fake_urlopen)
    args=Namespace(endpoint='https://example.test/v1/chat/completions',model='example',
                   max_steps=2,max_seconds=60,max_noop_repeats=6,
                   action_format='tool_calls',model_max_tokens=1024)
    trace=FakeTrace()
    model_driver(trace,args)
    assert len(sent)==2
    assert 'response_format' not in sent[0]
    assert sent[0]['tool_choice']=='auto'
    assert len(sent[0]['tools'])==6
    assert sent[0]['messages'][0]['content']==TOOL_SYSTEM
    assert [a['action'] for a in trace.actions] == ['button','finish']
    history=sent[1]['messages']
    assert history[-2]['role']=='tool' and history[-2]['tool_call_id']=='call1'
    assert history[-3]['role']=='assistant' and history[-3]['tool_calls'][0]['id']=='call1'
    assert history[-4]['role']=='user'
    assert history[-1]['role']=='user'
    assert any(kind=='final_response' and payload['message']=='Registration is not yet complete.'
               for kind,payload in trace.events)
