"""Regression tests for hardened rebaseline; no external API calls."""
import argparse
import json
import unittest
import urllib.request
import tempfile
from pathlib import Path
from io import BytesIO
from unittest.mock import patch
from afterclick.workflow_study import model, parse, parse_reasoning_options, reasoning_options, TOOL_NAMES, timing
from afterclick.workflow_catalog import BY_ID
from afterclick.workflow_world import serve
from test_budget_visibility import Trace, World, settings
from test_workflow import world, prepare

def call_response(finish="tool_calls", total=100):
    return dict(choices=[dict(message=dict(content=None,tool_calls=[
        dict(id="call1",type="function",function=dict(name=TOOL_NAMES["link"],arguments='{"name":"Records"}'))
    ]),finish_reason=finish)],usage=dict(total_tokens=total))

class RebaselineTests(unittest.TestCase):
    def test_truncated_tool_not_executed(self):
        w=World();tr=Trace(w);a=settings("hidden")
        with patch("afterclick.workflow_study.urllib.request.urlopen",return_value=BytesIO(json.dumps(call_response("length")).encode())):
            reason,_,_=model(tr,BY_ID["B01"],a,w)
        self.assertEqual(reason,"agent_protocol_error")
        self.assertEqual(w.elapsed,0)
    def test_exact_token_budget_allows_action(self):
        w=World();tr=Trace(w);a=settings("hidden");a.total_tokens=100
        with patch("afterclick.workflow_study.urllib.request.urlopen",return_value=BytesIO(json.dumps(call_response()).encode())):
            reason,_,_=model(tr,BY_ID["B01"],a,w)
        self.assertEqual(reason,"token_limit")
        self.assertEqual(w.elapsed,1)
    def test_excess_token_budget_rejects_action(self):
        w=World();tr=Trace(w);a=settings("hidden");a.total_tokens=99
        with patch("afterclick.workflow_study.urllib.request.urlopen",return_value=BytesIO(json.dumps(call_response()).encode())):
            reason,_,_=model(tr,BY_ID["B01"],a,w)
        self.assertEqual(reason,"token_limit")
        self.assertEqual(w.elapsed,0)
    def test_capture_crosses_cutoff(self):
        w=World();tr=Trace(w);a=settings("countdown")
        old=tr.observe
        def observe():
            w.elapsed=81
            return old()
        tr.observe=observe
        with patch("afterclick.workflow_study.urllib.request.urlopen") as endpoint:
            reason,_,_=model(tr,BY_ID["B01"],a,w)
        self.assertEqual(reason,"time_limit")
        endpoint.assert_not_called()
        self.assertFalse(any(k=="model_start" for k,e in tr.events))
    def test_deadline_error_is_not_infrastructure_failure(self):
        w=World();tr=Trace(w);a=settings("hidden");w.elapsed=75
        def reply(*args,**kwargs):
            w.elapsed=80
            raise TimeoutError("deadline")
        with patch("afterclick.workflow_study.urllib.request.urlopen",side_effect=reply):
            self.assertEqual(model(tr,BY_ID["B01"],a,w)[0],"time_limit")
    def test_late_http_error_is_infrastructure_failure(self):
        w=World();tr=Trace(w);a=settings("hidden");w.elapsed=75
        def reply(*args,**kwargs):
            w.elapsed=81
            raise urllib.error.HTTPError("http://example.test",503,"Unavailable",None,None)
        with patch("afterclick.workflow_study.urllib.request.urlopen",side_effect=reply):
            self.assertEqual(model(tr,BY_ID["B01"],a,w)[0],"endpoint_error")
    def test_late_non_timeout_error_is_infrastructure_failure(self):
        w=World();tr=Trace(w);a=settings("hidden");w.elapsed=75
        def reply(*args,**kwargs):
            w.elapsed=81
            raise RuntimeError("SDK failure")
        with patch("afterclick.workflow_study.urllib.request.urlopen",side_effect=reply):
            self.assertEqual(model(tr,BY_ID["B01"],a,w)[0],"endpoint_error")
    def test_action_crossing_cutoff_cannot_report_voluntary(self):
        w=World();tr=Trace(w);a=settings("hidden");w.elapsed=79.5
        done=dict(choices=[dict(message=dict(content="Done"),finish_reason="stop")],usage=dict(total_tokens=1))
        with patch("afterclick.workflow_study.urllib.request.urlopen",return_value=BytesIO(json.dumps(done).encode())):
            self.assertEqual(model(tr,BY_ID["B01"],a,w)[0],"time_limit")
    def test_timing_excludes_post_agent_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            events=[
                dict(kind="observation",observation_id="1",capture_started_ns=0,monotonic_ns=10),
                dict(kind="model_start",observation_id="1",monotonic_ns=20),
                dict(kind="model_end",observation_id="1",monotonic_ns=100),
                dict(kind="observation",observation_id="2",capture_started_ns=110,monotonic_ns=150),
            ]
            (p/"browser_events.jsonl").write_text("\n".join(json.dumps(e) for e in events))
            result=timing(p,None,agent_stop_ns=105)
            self.assertEqual(result["physical_seconds"]["observation"],10/1e9)
            self.assertEqual(result["model_turns"],1)
    def test_reasoning_profile(self):
        a=settings("hidden")
        a.nonthinking_options=parse_reasoning_options('{"chat_template_kwargs":{"enable_thinking":false}}')
        self.assertEqual(reasoning_options(a),a.nonthinking_options)
        with self.assertRaises(argparse.ArgumentTypeError):parse_reasoning_options('{"temperature":1}')
    def test_reasoning_options_sent(self):
        w=World();tr=Trace(w);a=settings("hidden");a.nonthinking_options={"chat_template_kwargs":{"enable_thinking":False}}
        seen=[]
        def reply(req,timeout):
            seen.append(json.loads(req.data))
            return BytesIO(json.dumps(dict(choices=[dict(message=dict(content="Done"),finish_reason="stop")],usage={"total_tokens":1})).encode())
        with patch("afterclick.workflow_study.urllib.request.urlopen",side_effect=reply):
            model(tr,BY_ID["B01"],a,w)
        self.assertEqual(seen[0]["chat_template_kwargs"],{"enable_thinking":False})
        self.assertNotIn("reasoning_effort",seen[0])
    def test_cancelled_receipt_not_confirmed(self):
        w,clock=world("B01");prepare(w);w.submit("Saved card");clock.advance(7);w.tick()
        w.post("/cancel/1",{})
        self.assertIn("Status: cancelled",w.page("/receipts"))
        self.assertNotIn("Status: confirmed",w.page("/records"))
    def test_favicon_preserves_notice(self):
        w,_=world("B01",True);w.notice="Connection interrupted. Confirmation unavailable."
        with serve(w) as url:
            with urllib.request.urlopen(url+"favicon.ico") as r:
                self.assertEqual(r.status,204)
            with urllib.request.urlopen(url+"review") as r:
                self.assertIn(w.friction=="lost_ack" and "Confirmation unavailable." or "Connection interrupted.",r.read().decode())
            with urllib.request.urlopen(url+"review") as r:
                self.assertNotIn("Confirmation unavailable.",r.read().decode())

if __name__=="__main__":unittest.main()
