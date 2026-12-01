"""Browser action protocol for constrained generation and audited execution.

Schema guarantees structure when supported by the serving engine; local checks
still verify each action's required fields. We retain invalid outputs as errors
rather than silently repairing them, so experimental traces remain faithful.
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

# OpenAI-compatible strict structured outputs require every declared field in
# `required`. A nullable value represents a field unused by an action. The
# parser below strips nulls and retains only the action-specific parameters.
ACTION_SCHEMA = {
    'type': 'object',
    'properties': {
        'action': {'type': 'string', 'enum': list(ACTION_NAMES)},
        **{k: {'type': ['number', 'null']} for k in ('x', 'y', 'dy', 'seconds')},
        **{k: {'type': ['string', 'null']} for k in ('name', 'key', 'message')},
    },
    'required': ['action', 'x', 'y', 'dy', 'seconds', 'name', 'key', 'message'],
    'additionalProperties': False,
}

class BrowserActionError(ValueError):
    """A model response violates the browser action protocol."""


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


def parse_browser_action(output):
    if not isinstance(output, str) or not output.strip():
        raise BrowserActionError('Model returned empty or non-text action')
    body = output.strip()
    # The fallback json_object / prompt_only modes may still produce Markdown.
    if body.startswith('```json') and body.endswith('```'):
        body = body[len('```json'):-3].strip()
    try:
        obj = json.loads(body)
    except json.JSONDecodeError as exc:
        raise BrowserActionError('Invalid JSON action: ' + str(exc)) from exc
    if not isinstance(obj, dict):
        raise BrowserActionError('Action must be a JSON object')
    kind = obj.get('action')
    if kind not in ACTION_NAMES:
        raise BrowserActionError('Unsupported action ' + repr(kind))
    unexpected = set(obj) - set(ACTION_SCHEMA['properties'])
    if unexpected:
        raise BrowserActionError('Unexpected action fields: ' + repr(sorted(unexpected)))
    required = ACTION_FIELDS[kind]
    for field in required:
        if field not in obj or obj[field] is None:
            raise BrowserActionError(f'Missing required field {field!r} for {kind!r}')
        val = obj[field]
        if field in NUMERIC_FIELDS:
            if type(val) not in (int, float) or not math.isfinite(val):
                raise BrowserActionError(f'Field {field!r} must be a finite number')
        elif not isinstance(val, str):
            raise BrowserActionError(f'Field {field!r} must be a string')
    for field, val in obj.items():
        if field == 'action' or field in required:
            continue
        if val is not None:
            raise BrowserActionError('Unexpected non-null field ' + repr(field) + ' for ' + repr(kind))
    return {'action': kind, **{field: obj[field] for field in required}}
