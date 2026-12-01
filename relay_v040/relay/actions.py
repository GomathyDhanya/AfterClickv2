"""Strict browser action protocol.

Each action is a distinct nested JSON-schema variant. The top-level wrapper
keeps the schema compatible with OpenAI-style constrained-response conventions
(root must be an object), while nested `anyOf` prevents unrelated parameters
from being emitted in a valid action. The browser executor receives only the
validated, compact command. Never silently repair model output.
"""
import json
import math

ACTION_NAMES = ('click', 'button', 'press', 'scroll', 'wait', 'finish')
ACTION_FIELDS = {
    'click': ('x', 'y'),
    'button': ('name',),
    'press': ('key',),
    'scroll': ('dy',),
    'wait': ('seconds',),
    'finish': ('message',),
}
NUMERIC_FIELDS = {'x', 'y', 'dy', 'seconds'}
STRING_FIELDS = {'name', 'key', 'message'}


def _action_variant(kind):
    fields = ACTION_FIELDS[kind]
    return {
        'type': 'object',
        'properties': {
            'action': {'type': 'string', 'enum': [kind]},
            **{f: {'type': 'number' if f in NUMERIC_FIELDS else 'string'} for f in fields},
        },
        'required': ['action', *fields],
        'additionalProperties': False,
    }


ACTION_SCHEMA = {
    'type': 'object',
    'properties': {'command': {'anyOf': [_action_variant(k) for k in ACTION_NAMES]}},
    'required': ['command'],
    'additionalProperties': False,
}


class BrowserActionError(ValueError):
    """Model response violates the browser action protocol."""


def action_response_format(mode):
    if mode == 'json_schema':
        return {
            'type': 'json_schema',
            'json_schema': {
                'name': 'relay_browser_action',
                'strict': True,
                'schema': ACTION_SCHEMA,
            },
        }
    if mode == 'json_object':
        return {'type': 'json_object'}
    if mode == 'prompt_only':
        return None
    raise ValueError('Unknown action format: ' + repr(mode))


def parse_browser_action(output, mode='json_schema'):
    if not isinstance(output, str) or not output.strip():
        raise BrowserActionError('Model returned empty or non-text action')
    body = output.strip()
    if body.startswith('```json') and body.endswith('```'):
        body = body[len('```json'):-3].strip()
    try:
        obj = json.loads(body)
    except json.JSONDecodeError as exc:
        raise BrowserActionError('Invalid JSON action: ' + str(exc)) from exc
    if not isinstance(obj, dict):
        raise BrowserActionError('Action must be a JSON object')

    if mode == 'json_schema':
        if set(obj) != {'command'} or not isinstance(obj['command'], dict):
            raise BrowserActionError('Expected a single "command" object for strict action format')
        command = obj['command']
    elif mode in ('json_object', 'prompt_only'):
        command = obj
    else:
        raise ValueError('Unknown action format: ' + repr(mode))

    kind = command.get('action')
    if kind not in ACTION_NAMES:
        raise BrowserActionError('Unsupported action ' + repr(kind))
    required = ACTION_FIELDS[kind]
    allowed = {'action', *required}
    unexpected = set(command) - allowed
    if unexpected:
        raise BrowserActionError('Unexpected action fields: ' + repr(sorted(unexpected)))
    for field in required:
        if field not in command or command[field] is None:
            raise BrowserActionError(f'Missing required field {field!r} for {kind!r}')
        val = command[field]
        if field in NUMERIC_FIELDS:
            if type(val) not in (int, float) or not math.isfinite(val):
                raise BrowserActionError(f'Field {field!r} must be a finite number')
        elif not isinstance(val, str) or (field in ('name', 'key') and not val.strip()):
            raise BrowserActionError(f'Field {field!r} must be a nonempty string')
    return {'action': kind, **{field: command[field] for field in required}}
