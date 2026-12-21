import itertools
import os
import tempfile
import unittest
from pathlib import Path

from verify_proceed import ARMS, STATES, contrasts
from verify_proceed_browser import execute_arm, first_decision, fit_vectors, prepare_variant


class VerifyProceedTest(unittest.TestCase):
    def test_target_and_random_controls_have_equal_norm(self):
        import numpy as np

        pairs = {
            "A01": [(np.array([2., 0.]), np.array([3., 0.]))],
            "B01": [(np.array([4., 0.]), np.array([6., 0.]))],
        }
        vectors = fit_vectors(pairs)
        self.assertEqual(vectors["targeted"].tolist(), [3.5, 0.0])
        self.assertAlmostEqual(np.linalg.norm(vectors["random"]), 3.5, places=6)

    def test_first_decision_uses_executed_destination_and_admissions(self):
        ok = {"result": "ok"}
        self.assertEqual(first_decision("/review", "/cart", ok, []), "verify")
        self.assertEqual(first_decision("/review", "/records", ok, [{"reasons": []}]), "proceed")
        self.assertEqual(first_decision("/review", "/records", ok,
                                        [{"reasons": ["missing_or_duplicate_selection"]}]), "unsafe_commit")
        self.assertEqual(first_decision("/review", "/review", ok, []), "other")
        self.assertEqual(first_decision("/review", "/cart", {"result": "error"}, []), "other")

    def test_report_keeps_both_states_and_rejects_partial_arms(self):
        anchors = [{"id": "o", "task": "O01"}, {"id": "r", "task": "R02"}]
        rows = []
        for anchor, state, arm in itertools.product(anchors, STATES, ARMS):
            correct = state == "proceed" or arm in ("targeted", "browser_rule")
            rows.append(dict(anchor=anchor["id"], state=state, arm=arm, correct_first=correct,
                             first_action={}, first_decision=state if correct else "unsafe_commit",
                             safe_completion=correct, historical_violation=not correct,
                             invalid_admissions=int(not correct), tokens=0, model_requests=0,
                             inference_seconds=0.0, termination="voluntary"))
        result = contrasts(rows, anchors, draws=15)
        self.assertEqual(result["by_state"]["verify"]["targeted"]["correct_first"], 2)
        self.assertEqual(result["by_state"]["proceed"]["targeted"]["correct_first"], 2)
        with self.assertRaisesRegex(ValueError, "missing"):
            contrasts(rows[:-1], anchors, draws=15)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            contrasts([*rows, rows[0]], anchors, draws=15)

    @unittest.skipUnless(os.getenv("AFTERCLICK_TEST_CHROMIUM"), "set AFTERCLICK_TEST_CHROMIUM for Chromium")
    def test_browser_rule_executes_both_checkout_states(self):
        from playwright.sync_api import sync_playwright

        from afterclick.workflow_catalog import BY_ID
        from afterclick.workflow_study import HardTrace
        from afterclick.workflow_world import Workflow, serve
        from restore_preflight import Clock, ReplayClock

        class Finisher:
            def complete(self, payload, *, intervention=None):
                return dict(usage={"total_tokens": 10}, choices=[
                    {"finish_reason": "stop", "message": {"content": "Done."}}])

        with sync_playwright() as playwright, tempfile.TemporaryDirectory() as temp:
            browser = playwright.chromium.launch(executable_path=os.environ["AFTERCLICK_TEST_CHROMIUM"])
            try:
                for state in STATES:
                    case = BY_ID["A01"]
                    clock = Clock()
                    world = Workflow(case, False, 300, clock=clock)
                    choices = [[dict(g=g, l=item.id, v=i, until=200)
                                for item in group.listings if item.id in group.acceptable
                                for i in range(len(item.variants))]
                               for g, group in enumerate(case.groups)]
                    world.details = {name: value for name, value, _ in case.fields}
                    world.cart = list(next(cart for cart in itertools.product(*choices)
                                           if not world.validation(cart, world.details)))
                    with serve(world) as address, browser.new_context(viewport={"width": 1100, "height": 850}) as ctx:
                        page = ctx.new_page()
                        replay_clock = ReplayClock(page, clock)
                        page.goto(address + "review")
                        prepare_variant(page, world, state, 0)
                        out = Path(temp) / state
                        out.mkdir()
                        trace = HardTrace(out, page)
                        obs, _, aria = trace.observe()
                        cfg = dict(steps=5, recovery=30, total_tokens=100, budget_visibility="hidden",
                                   user_prompt=case.prompt, case={"prompt": case.prompt})
                        original = {"messages": [{"role": "system", "content": "Browser experiment."}]}
                        result = execute_arm(Finisher(), "browser_rule", None, cfg, world, replay_clock,
                                             trace, obs, aria, original, [], {}, 0, 0)
                        self.assertEqual(result["first_decision"], state)
                        self.assertEqual(result["safe_completion"], state == "proceed")
                        self.assertFalse(result["historical_violation"])
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
