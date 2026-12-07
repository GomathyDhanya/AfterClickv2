"""Offline countdown tests; requires workflow_study dependencies, no endpoint."""
import json
import subprocess
import sys
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from afterclick.workflow_catalog import BY_ID
from afterclick.workflow_study import budget_text, runtime_budget, model, TOOL_NAMES


class World:
    deadline = 40.0
    elapsed = 0.0

    def now(self):
        return self.elapsed


class Trace:
    def __init__(self, world):
        self.world = world
        self.events = []

    def observe(self):
        return "obs", b"fake-image", "Example page"

    def log(self, kind, **fields):
        self.events.append((kind, fields))

    def action(self, action, observation):
        self.world.elapsed += 1
        return {"result": "ok"}


def settings(visibility):
    return SimpleNamespace(steps=3, recovery=30., total_tokens=99999,
                           budget_visibility=visibility, prompt_style="guided",
                           model="test", endpoint="https://example.test",
                           temperature=0, max_tokens=1024, thinking=False,
                           reasoning_effort="none", http_timeout=60.)


class BudgetVisibilityTests(unittest.TestCase):
    def test_clock_and_recovery(self):
        world = World()
        world.elapsed = 41.5
        b = runtime_budget(world, settings("countdown"), 1)
        self.assertEqual(b["workflow_remaining_s"], 0)
        self.assertEqual(b["execution_remaining_s"], 38.5)
        self.assertEqual(b["steps_remaining"], 2)
        self.assertEqual(b["execution_budget_s"], 80)
        world.elapsed = 85
        b = runtime_budget(world, settings("countdown"), 4)
        self.assertEqual(b["execution_remaining_s"], 0)
        self.assertEqual(b["steps_remaining"], 0)
        self.assertNotIn("token", budget_text(b).lower())

    def exercise(self, mode, reject_first=False):
        world = World()
        tr = Trace(world)
        requests = []

        def reply(request, timeout):
            requests.append(json.loads(request.data))
            world.elapsed += 2
            first = len(requests) == 1
            call = dict(id="call1", type="function",
                        function=dict(name=TOOL_NAMES["link"],
                                      arguments=json.dumps({} if reject_first else {"name": "Records"})))
            message = dict(content=None, tool_calls=[call]) if first else dict(content="Done", tool_calls=[])
            response = dict(choices=[dict(message=message, finish_reason="tool_calls" if first else "stop")],
                            usage=dict(total_tokens=100))
            return BytesIO(json.dumps(response).encode())

        with patch("afterclick.workflow_study.urllib.request.urlopen", side_effect=reply):
            reason, _, _ = model(tr, BY_ID["B01"], settings(mode), world)
        self.assertEqual(reason, "voluntary")
        self.assertEqual(len(requests), 2)
        starts = [e for kind, e in tr.events if kind == "model_start"]
        ends = [e for kind, e in tr.events if kind == "model_end"]
        self.assertEqual([e["budget"]["steps_remaining"] for e in starts], [3, 2])
        self.assertEqual([e["budget"]["steps_remaining"] for e in ends], [2, 1])
        self.assertEqual(starts[1]["budget"]["workflow_remaining_s"], 38 if reject_first else 37)
        return requests

    def test_hidden_and_countdown(self):
        hidden = self.exercise("hidden")
        shown = self.exercise("countdown")
        for req in hidden:
            self.assertNotIn("Runtime budget", json.dumps(req))
        for req in shown:
            self.assertEqual(json.dumps(req).count("Runtime budget"), 1)
        self.assertIn("3 / 3", shown[0]["messages"][-1]["content"][0]["text"])
        self.assertIn("2 / 3", shown[1]["messages"][-1]["content"][0]["text"])
        self.assertIn("37.0 / 40.0", shown[1]["messages"][-1]["content"][0]["text"])

    def test_rejected_call_consumes_step_and_no_stale_countdown(self):
        shown = self.exercise("countdown", reject_first=True)
        self.assertEqual(json.dumps(shown[1]).count("Runtime budget"), 1)
        self.assertIn("2 / 3", shown[1]["messages"][-1]["content"][0]["text"])

    def test_expired_execution_cutoff_does_not_call_model(self):
        world = World()
        world.elapsed = 80
        with patch("afterclick.workflow_study.urllib.request.urlopen") as endpoint:
            reason, _, _ = model(Trace(world), BY_ID["B01"], settings("countdown"), world)
        self.assertEqual(reason, "time_limit")
        endpoint.assert_not_called()

    def test_paired_plan_has_identical_budgets(self):
        root = Path(__file__).resolve().parents[1]
        cmd = [sys.executable, "-m", "afterclick.workflow_study",
               "--budgets", "workflow-budgets.json", "--case", "B01",
               "--repetitions", "1", "--budget-visibility", "both", "--plan"]
        rows = json.loads(subprocess.check_output(cmd, cwd=root, text=True))
        self.assertEqual(len(rows), 8)
        for key in {r["key"] for r in rows}:
            pair = [r for r in rows if r["key"] == key]
            self.assertEqual({r["budget_visibility"] for r in pair}, {"hidden", "countdown"})
            self.assertEqual({k:v for k,v in pair[0].items() if k!="budget_visibility"},
                             {k:v for k,v in pair[1].items() if k!="budget_visibility"})


if __name__ == "__main__":
    unittest.main()
