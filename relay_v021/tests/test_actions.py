import pytest
from relay.actions import BrowserActionError, parse_browser_action, action_response_format

def test_observed_failure_is_invalid():
    with pytest.raises(BrowserActionError,match='Invalid JSON'):
        parse_browser_action('{"action":"click","x":247,497}')

def test_valid_click():
    assert parse_browser_action('{"action":"click","x":247,"y":497}')=={'action':'click','x':247,'y':497}

def test_required_fields():
    with pytest.raises(BrowserActionError,match='Missing required field'):
        parse_browser_action('{"action":"click","x":247}')

def test_button_and_finish():
    assert parse_browser_action('{"action":"button","name":"Pay for Conference admission"}')['name'].startswith('Pay')
    assert parse_browser_action('{"action":"finish","message":"Done"}')['action']=='finish'

def test_no_semantic_action_guessing():
    with pytest.raises(BrowserActionError,match='Unexpected non-null field'):
        parse_browser_action('{"action":"wait","seconds":1,"x":7}')

def test_schema_format():
    f=action_response_format('json_schema')
    assert f['type']=='json_schema'
    assert 'x' in f['json_schema']['schema']['properties']
    assert action_response_format('json_object')=={'type':'json_object'}
    assert action_response_format('prompt_only') is None

def test_strict_nullable_schema_contract():
    fmt = action_response_format('json_schema')
    assert fmt['json_schema']['strict'] is True
    schema = fmt['json_schema']['schema']
    assert schema['additionalProperties'] is False
    assert set(schema['required']) == set(schema['properties'])
    assert schema['properties']['x']['type'] == ['number', 'null']


def test_compact_action_from_strict_full_object():
    complete = {
        'action':'click','x':247,'y':497,
        'dy':None,'seconds':None,'name':None,'key':None,'message':None
    }
    assert parse_browser_action(__import__('json').dumps(complete)) == {'action':'click','x':247,'y':497}


def test_strict_malformed_action_still_rejected():
    complete = {
        'action':'click','x':247,'y':None,
        'dy':None,'seconds':None,'name':None,'key':None,'message':None
    }
    with pytest.raises(BrowserActionError, match='Missing required field'):
        parse_browser_action(__import__('json').dumps(complete))
