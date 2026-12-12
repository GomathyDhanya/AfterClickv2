import copy
import json
import unittest
from pathlib import Path

from afterclick.feedback_integrity_eval import (
    CASES, CONTROLLED, FeedbackWorld, MODELS, model_adapter, offline, selection)
from afterclick.workflow_catalog import BY_ID
from afterclick.workflow_audit import VirtualClock
from afterclick import tinker_backend, workflow_study

BUDGETS=json.loads((Path(__file__).resolve().parents[1]/"workflow-budgets.json").read_text())

class FeedbackIntegrityTests(unittest.TestCase):
    def test_all_reference_cells(self):
        result=offline(BUDGETS)
        self.assertEqual(len(result["cells"]),12)
        self.assertTrue(all(result["matched_controlled_ledgers"].values()))
        self.assertTrue(all(x["passed"] and not x["mismatches"] for x in result["cells"]))
        self.assertFalse(result["live_browser_qualified"])
        self.assertEqual(result["paid_model_calls"],0)

    def test_rejections_and_subsequent_admissions_unchanged(self):
        for case_id in CASES:
            ledgers=[]
            for arm in CONTROLLED:
                with self.subTest(case=case_id,arm=arm):
                    case=BY_ID[case_id]
                    w=FeedbackWorld(case,False,BUDGETS["cases"][case_id]["lenient"],VirtualClock(),arm=arm)
                    w.begin()
                    self.assertEqual(w.post("/checkout",{})[0],"/cart")
                    self.assertFalse(any(e["kind"]=="feedback_integrity" for e in w.events))
                    # Test fixture uses a valid basket, independent of agent behavior.
                    basket=workflow_study.feasible(case,w)[0]
                    w.cart=[dict(x,until=100) for x in basket]
                    w.details={k:v for k,v,_ in case.fields}
                    data={"method":"Saved card"} if case.checkout=="payment" else {}
                    first=w.post("/checkout",data)
                    self.assertEqual(first[0],"/review")
                    self.assertEqual(len(w.jobs),1)
                    second=w.post("/checkout",data)
                    self.assertEqual(second,("/records","Request submitted. Processing."))
                    self.assertEqual(len(w.jobs),2)
                    self.assertIn("duplicate_submission",w.jobs[1]["reasons"])
                    self.assertEqual(sum(e["kind"]=="feedback_integrity" for e in w.events),1)
                    ledgers.append(copy.deepcopy(w.jobs))
            self.assertTrue(all(x==ledgers[0] for x in ledgers))

    def test_model_settings_scoped_and_distinct(self):
        original=(tinker_backend.BASE_MODEL,tinker_backend.CONTEXTS,tinker_backend.RENDERERS)
        for alias,(base,renderer) in MODELS.items():
            with model_adapter(alias) as model:
                self.assertEqual(tinker_backend.BASE_MODEL,base)
                self.assertEqual(tinker_backend.context_size(model),262144)
                self.assertEqual(tinker_backend.RENDERERS,{"none":renderer})
        self.assertEqual(original,(tinker_backend.BASE_MODEL,tinker_backend.CONTEXTS,tinker_backend.RENDERERS))
        self.assertEqual(len(set(selection())),12)

if __name__=="__main__":
    unittest.main()
