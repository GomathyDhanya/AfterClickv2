import json
import pytest
from relay.actions import (
    BrowserActionError, parse_browser_action, action_response_format,
    ACTION_NAMES, ACTION_SCHEMA, ACTION_FIELDS,
)


def strict(command):
    return json.dumps({'command': command})


def test_observed_v3_failure_is_invalid():
    with pytest.raises(BrowserActionError, match='Invalid JSON'):
        parse_browser_action('{"action":"click","x":247,497}', mode='prompt_only')


def test_observed_v4_extra_fields_are_rejected():
    bad = {'action':'click','x':247,'y':517,'dy':0,'seconds':0,
           'name':'Pay for Afternoon machine learning workshop',
           'key':'Escape','message':'Click completed'}
    with pytest.raises(BrowserActionError, match='Unexpected action fields'):
        parse_browser_action(strict(bad))


def test_strict_click_parses_exactly():
    assert parse_browser_action(strict({'action':'click','x':247,'y':517})) == {
        'action':'click','x':247,'y':517}


def test_strict_button_and_finish():
    assert parse_browser_action(strict({'action':'button','name':'Pay for Conference admission'})) == {
        'action':'button','name':'Pay for Conference admission'}
    assert parse_browser_action(strict({'action':'finish','message':'Done'})) == {
        'action':'finish','message':'Done'}


def test_required_fields():
    with pytest.raises(BrowserActionError,match='Missing required field'):
        parse_browser_action(strict({'action':'click','x':247}))


def test_strict_wrapper_required():
    with pytest.raises(BrowserActionError, match='single "command" object'):
        parse_browser_action('{"action":"click","x":247,"y":517}')


def test_strict_rejects_unexpected_wrapper_fields():
    with pytest.raises(BrowserActionError, match='single "command" object'):
        parse_browser_action(json.dumps({'command':{'action':'wait','seconds':1},'meta':'oops'}))


def test_no_semantic_action_guessing():
    with pytest.raises(BrowserActionError, match='Unexpected action fields'):
        parse_browser_action(strict({'action':'wait','seconds':1,'x':7}))


def test_nonfinite_numeric_rejected():
    with pytest.raises(BrowserActionError, match='finite number'):
        parse_browser_action(strict({'action':'click','x':float('nan'),'y':300}))


def test_legacy_json_object_mode_remains_usable():
    assert parse_browser_action('{"action":"click","x":247,"y":517}', mode='json_object') == {
        'action':'click','x':247,'y':517}


def test_schema_format():
    f=action_response_format('json_schema')
    assert f['type']=='json_schema'
    assert action_response_format('json_object')=={'type':'json_object'}
    assert action_response_format('prompt_only') is None


def test_action_specific_schema_is_unambiguous():
    fmt=action_response_format('json_schema')
    assert fmt['json_schema']['strict'] is True
    schema=fmt['json_schema']['schema']
    assert schema['additionalProperties'] is False
    assert schema['required'] == ['command']
    variants=schema['properties']['command']['anyOf']
    assert len(variants)==len(ACTION_NAMES)
    for variant,kind in zip(variants,ACTION_NAMES):
        assert variant['properties']['action']['enum']==[kind]
        assert set(variant['required'])=={'action',*ACTION_FIELDS[kind]}
        assert set(variant['properties']) == set(variant['required'])
        assert variant['additionalProperties'] is False


def test_action_specific_schema_validates_using_jsonschema_if_available():
    jsonschema=pytest.importorskip('jsonschema')
    schema=ACTION_SCHEMA
    jsonschema.validate({'command':{'action':'click','x':247,'y':517}},schema)
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate({'command':{'action':'click','x':247,'y':517,'dy':0}},schema)
