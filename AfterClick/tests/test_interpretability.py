import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from afterclick.interpretability.provenance import capture_prompt, capture_logprobs
from afterclick.interpretability.collect import decisions, request_for, business_outcome, action_category
from afterclick.interpretability.replay import select_rows
from afterclick.interpretability.pairs import variant
from afterclick.workflow_world import Workflow
from afterclick.workflow_catalog import BY_ID


class MechanisticTests(unittest.TestCase):
    def test_native_capture(self):
        chunks=[NS(type="encoded_text",tokens=[1,2]), NS(type="image",data=b"abc",format="png",expected_tokens=3)]
        out=capture_prompt(NS(chunks=chunks,length=5))
        self.assertTrue(out["portable_complete"])
        self.assertEqual(out["chunks"][0]["tokens"],[1,2])
        self.assertEqual(out["chunks"][1]["data_b64"],"YWJj")
        self.assertFalse(capture_prompt(NS(chunks=chunks,length=9))["portable_complete"])
        self.assertEqual(capture_logprobs(NS(tokens=[1,2],logprobs=[-1.,float("nan")])),[-1.,None])
        self.assertIsNone(capture_logprobs(NS(tokens=[1,2],logprobs=[-1.])))

    def test_snapshot_nonmutating_and_detached(self):
        w=Workflow(BY_ID["B01"],False,100,clock=lambda:1000.)
        w.begin()
        w.cart=[{"until":0,"g":0}]
        seq=w.seq
        snap=w.private_snapshot()
        self.assertEqual(w.seq,seq)
        self.assertEqual(snap["expired_hold_count"],1)
        snap["cart"][0]["g"]=999
        self.assertEqual(w.cart[0]["g"],0)
        self.assertEqual(len(w.cart),1)

    def test_countdown_pair(self):
        payload={"messages":[{"role":"system","content":"system"},{"role":"user","content":[{"type":"text","text":"prompt"},{"type":"image_url","image_url":{"url":"data"}}]}]}
        budget=dict(workflow_budget_s=100,execution_budget_s=150,steps_remaining=5,steps_limit=10)
        low,high=variant(payload,budget,.1),variant(payload,budget,.8)
        self.assertIn("10.0 / 100.0",low["messages"][-1]["content"][0]["text"])
        self.assertIn("80.0 / 100.0",high["messages"][-1]["content"][0]["text"])
        self.assertEqual(low["messages"][-1]["content"][1],high["messages"][-1]["content"][1])
        self.assertEqual(payload["messages"][-1]["content"][0]["text"],"prompt")

    def test_business_semantics_separate_from_browser_execution(self):
        self.assertEqual(business_outcome([{"kind":"rejected","reason":"empty_basket"}]),["rejected"])
        self.assertEqual(business_outcome([{"kind":"settlement"}]),["no_business_event_observed"])
        self.assertEqual(action_category({"action":"link","name":"Receipts"}),"verification_candidate")
        self.assertEqual(action_category({"action":"button","name":"Pay and submit"}),"commitment_candidate")
    def test_replay_excludes_invalid_and_unverified_episodes(self):
        rows=[dict(task="O03",episode_valid=v,admission_risk=True) for v in (True,False,None)]
        self.assertEqual(select_rows(rows,"admission_risk",10),rows[:1])
    def test_admission_attribution_by_job_not_settlement_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"config.json").write_text(json.dumps({"case":{"id":"B01"},"oracle":False}))
            (p/"result.json").write_text(json.dumps({"valid":True,"termination":"voluntary","jobs":[{"id":1,"state":"confirmed","valid":False}],"events":[{"seq":2,"kind":"admitted","job":1,"reasons":["duplicate"]},{"seq":3,"kind":"settled","job":1}]}))
            rows=[
                {"kind":"model_start","observation_id":"o","request":{"messages":[]},"step":0},
                {"kind":"private_state","phase":"before_action","state":{"seq":1}},
                {"kind":"action_start","action":{"action":"button"}},
                {"kind":"private_state","phase":"after_action","state":{"seq":2}},
                {"kind":"model_start","observation_id":"p","request":{"messages":[]},"step":1},
            ]
            for row in rows:row.setdefault("observation_id","o")
            (p/"browser_events.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
            first,second=list(decisions(p))
            self.assertTrue(first["episode_valid"])
            self.assertEqual(first["business_outcome"],["admitted"])
            self.assertTrue(first["admission_risk"])
            self.assertTrue(first["settled_invalid"])
            self.assertIsNone(second["admission_risk"])
            self.assertEqual(request_for(p,first),{"messages":[]})

if __name__=="__main__":
    unittest.main()
