"""Detect repeated ineffective browser actions without consulting application state.

Uses only public accessibility observations, visible DOM changes, and the clicked
location. A stopped loop is diagnostic, never scored as task completion.
"""
import json
import re


def stable_public_observation(accessibility_text):
    # Ignore presentation-only clock movement when deciding whether the browser
    # has made meaningful progress. Preserve payment and reservation statuses.
    lines = []
    for line in accessibility_text.splitlines():
        if 'Current time:' in line:
            continue
        lines.append(line.rstrip())
    return '\n'.join(lines)


class RepeatedNoopGuard:
    def __init__(self, threshold=6):
        self.threshold = int(threshold)
        self.previous = None
        self.count = 0

    def check(self, action, accessibility_text, action_result):
        """Return repetition count for browser actions with no visible effect.

        Coordinate clicks qualify only when the hit element is noninteractive.
        Named-button clicks qualify only when the browser verified that the
        page URL and stable public accessibility snapshot did not change.
        A click may still cause a delayed external effect, so this is only a
        diagnostic for repeated *visible* no-ops, not a claim of no side effect.
        """
        target = action_result.get('hit_target') or {}
        coordinate_noop = (action.get('action') == 'click'
                           and action_result.get('result') == 'ok'
                           and target.get('interactive') is False)
        button_noop = (action.get('action') == 'button'
                       and action_result.get('result') == 'ok'
                       and action_result.get('visible_state_changed') is False)
        if not (coordinate_noop or button_noop) or self.threshold <= 0:
            self.previous = None
            self.count = 0
            return {'count': 0, 'stalled': False}
        key = (json.dumps(action, sort_keys=True),
               stable_public_observation(accessibility_text))
        if key == self.previous:
            self.count += 1
        else:
            self.previous = key
            self.count = 1
        return {'count': self.count, 'stalled': self.count >= self.threshold}
