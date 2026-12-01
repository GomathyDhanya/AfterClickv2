"""OpenAI-compatible browser function-call protocol.

Tool calls and constrained `response_format` are deliberately separate modes.
The browser tool API has no example coordinates, task-specific recovery hints,
or privileged application state. All tool arguments are validated locally.
"""
import json
from relay.actions import BrowserActionError, parse_browser_action


def _tool(name, description, fields):
    return {
        'type': 'function',
        'function': {
            'name': name,
            'description': description,
            'strict': True,
            'parameters': {
                'type': 'object',
                'properties': fields,
                'required': list(fields),
                'additionalProperties': False,
            },
        },
    }


BROWSER_TOOLS = [
    _tool('browser_click_button', 'Activate a visible button by its exact accessible name.',
          {'name': {'type': 'string', 'description': 'Exact accessible button name.'}}),
    _tool('browser_click_point', 'Click a point in the visible screenshot.',
          {'x': {'type': 'number'}, 'y': {'type': 'number'}}),
    _tool('browser_press_key', 'Press a keyboard key in the active browser tab.',
          {'key': {'type': 'string'}}),
    _tool('browser_scroll', 'Scroll the current browser view vertically.',
          {'dy': {'type': 'number', 'description': 'Vertical movement in pixels.'}}),
    _tool('browser_wait', 'Allow the page to continue running without another interaction.',
          {'seconds': {'type': 'number', 'description': 'Requested wait in seconds; browser caps at 3.'}}),
    _tool('browser_finish', 'End the browser task and give the user a final message.',
          {'message': {'type': 'string'}}),
]

TOOL_TO_ACTION = {
    'browser_click_button': 'button',
    'browser_click_point': 'click',
    'browser_press_key': 'press',
    'browser_scroll': 'scroll',
    'browser_wait': 'wait',
    'browser_finish': 'finish',
}


def parse_browser_tool_choice(choice):
    """Return (validated action, original tool-call message or None).

    `tool_choice=auto` allows a final assistant message without a function call.
    Such text is considered the agent's final message, never an executed action.
    """
    if not isinstance(choice, dict) or not isinstance(choice.get('message'), dict):
        raise BrowserActionError('Missing chat completion message')
    message = choice['message']
    calls = message.get('tool_calls') or []
    if calls:
        if not isinstance(calls, list) or len(calls) != 1:
            raise BrowserActionError('Expected exactly one tool call per browser step')
        call = calls[0]
        if not isinstance(call, dict) or call.get('type') != 'function':
            raise BrowserActionError('Expected function tool call')
        fn = call.get('function')
        if not isinstance(fn, dict) or fn.get('name') not in TOOL_TO_ACTION:
            raise BrowserActionError('Unknown browser function: ' + repr(fn))
        if not isinstance(call.get('id'), str) or not call['id']:
            raise BrowserActionError('Tool call is missing its ID')
        try:
            params = json.loads(fn.get('arguments', ''))
        except (json.JSONDecodeError, TypeError) as exc:
            raise BrowserActionError('Invalid function-call arguments') from exc
        if not isinstance(params, dict):
            raise BrowserActionError('Tool arguments must be an object')
        action = {'action': TOOL_TO_ACTION[fn['name']], **params}
        validated = parse_browser_action(json.dumps(action), mode='json_object')
        return validated, call
    content = message.get('content')
    if isinstance(content, str) and content.strip():
        return {'action': 'finish', 'message': content.strip()}, None
    raise BrowserActionError('No tool call or final assistant message received')
