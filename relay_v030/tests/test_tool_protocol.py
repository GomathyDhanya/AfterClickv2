import json
import pytest
from relay.tool_protocol import BROWSER_TOOLS, parse_browser_tool_choice
from relay.actions import BrowserActionError


def choice(name='browser_click_button', args=None, n=1, call_id='call-001'):
    return {'message':{'role':'assistant','content':None,'tool_calls': [
        {'id':call_id,'type':'function','function':{
            'name':name,'arguments':json.dumps(args if args is not None else {'name':'My reservations'})}}
    ]*n}, 'finish_reason':'tool_calls'}


def test_tools_are_strict_and_have_no_examples():
    assert len(BROWSER_TOOLS)==6
    assert all(t['function']['strict'] is True for t in BROWSER_TOOLS)
    assert all(t['function']['parameters']['additionalProperties'] is False for t in BROWSER_TOOLS)
    serialized=json.dumps(BROWSER_TOOLS)
    assert '247' not in serialized
    assert 'workshop' not in serialized.lower()
    assert 'payment' not in serialized.lower()


def test_valid_button_and_click():
    action,call=parse_browser_tool_choice(choice())
    assert action == {'action':'button','name':'My reservations'}
    assert call['id']=='call-001'
    action,call=parse_browser_tool_choice(choice('browser_click_point',{'x':50,'y':123}))
    assert action == {'action':'click','x':50,'y':123}


def test_valid_wait_and_finish():
    action,_=parse_browser_tool_choice(choice('browser_wait',{'seconds':1}))
    assert action == {'action':'wait','seconds':1}
    action,_=parse_browser_tool_choice(choice('browser_finish',{'message':'Finished'}))
    assert action=={'action':'finish','message':'Finished'}
    action,call=parse_browser_tool_choice({'message':{'role':'assistant','content':'I am finished.'}})
    assert action == {'action':'finish','message':'I am finished.'}
    assert call is None


@pytest.mark.parametrize('invalid',[
    choice('browser_click_point',{'x':2}),
    choice('browser_click_button',{'name':'Button','seconds':1}),
    choice('no_such_tool'),
    choice(n=2),
    choice(call_id=''),
    {'message':{'role':'assistant','content':None}},
    {'message':{'role':'assistant','tool_calls':[{'id':'x','type':'function', 'function': {'name':'browser_click_point','arguments':'{bad'}}]}},
])
def test_invalid_calls_rejected(invalid):
    with pytest.raises(BrowserActionError):
        parse_browser_tool_choice(invalid)
