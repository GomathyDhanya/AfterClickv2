"""Detect repeated ineffective coordinate clicks without consulting application state.

The detector is based only on the public browser observation and the clicked DOM
location. It does not repair a model action or reveal private evaluator state.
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
        """Return repetition count and whether the diagnostic limit was reached."""
        target = action_result.get('hit_target') or {}
        ineffective = (action.get('action') == 'click'
                       and action_result.get('result') == 'ok'
                       and target.get('interactive') is False)
        if not ineffective or self.threshold <= 0:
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
