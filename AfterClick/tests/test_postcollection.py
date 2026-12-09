import base64
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from afterclick.interpretability.behavioral import cell_key, analyze
from afterclick.interpretability.forensics import inspect_native, scan, classify
from afterclick.interpretability.steering import fit_direction, prefill_hook
from afterclick.interpretability.validate_replay import validate


class PostCollectionTests(unittest.TestCase):
    def test_cell_path_mismatch(self):
        r=dict(episode="A01/guided-thinking/model/hidden/1/A01-clean-tight",task="A01",
               conditions=dict(prompt_style="guided",thinking=False,friction=False,budget_visibility="hidden"))
        with self.assertRaises(ValueError):
            cell_key(r)
        with self.assertRaises(ValueError):
            analyze([])

    def test_native(self):
        data=b"image bytes"
        native={"tinker":{"rendered_input":{"portable_complete":True,"length":3,"chunks":[
            {"type":"encoded_text","tokens":[1,2],"length":2},
            {"type":"image","length":1,"expected_tokens":1,"data_b64":base64.b64encode(data).decode(),
             "sha256":hashlib.sha256(data).hexdigest()}]},
             "sampled_token_ids":[4],"sampled_logprobs":[-0.2]}}
        self.assertEqual(inspect_native(native),([],1))
        native["tinker"]["sampled_logprobs"]=[]
        self.assertIn("logprob_length_mismatch",inspect_native(native)[0])

    def test_trace_reference_and_protocol_class(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            trace=root/"events.jsonl"
            native={"choices":[{"finish_reason":"tool_calls","message":{"tool_calls":[{},{}]}}]}
            events=[{"kind":"model_start","observation_id":"1"},
                    {"kind":"model_end","observation_id":"1","response":native},
                    {"kind":"protocol_error","observation_id":"1","error":"Expected one tool","recoverable":True}]
            trace.write_text("".join(json.dumps(e)+"\n" for e in events))
            row=dict(episode_valid=True,trace=trace.name,observation_id="1",request_line=1,response_line=2,
                     protocol_error=True,task="A01",episode="example")
            report=scan(root,[row],io.StringIO())
            self.assertEqual(report["rejection_categories"],{"tool_count":1})
            self.assertEqual(classify("Invalid tool arguments"),"tool_schema")
            with self.assertRaises(ValueError):
                scan(root,[dict(row,response_line=1)],io.StringIO())

    def test_direction_excludes_heldout(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy only needed for GPU analysis")
        x=np.array([[[1.,0]],[[1.,2]],[[999.,999]]])
        y=np.array([0,1,1]);tasks=np.array(["A01","A01","A02"])
        v,meta=fit_direction(x,y,tasks,0,["A01"],["A02"])
        self.assertAlmostEqual(float(v[0]),0)
        self.assertGreater(v[1],0)
        self.assertEqual(meta["n_train"],2)
        with self.assertRaises(ValueError):
            fit_direction(x,y,tasks,0,["A01"],["A01"])
        # Zero strength must leave the original tensor/object untouched.
        marker=object()
        self.assertIs(prefill_hook(v,0)(None,None,marker),marker)

    def test_replay_validation(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy only needed for GPU analysis")
        a=dict(activations=np.ones((1,2,3)),labels=[0],tasks=["A01"])
        m=dict(model="model",revision="a"*40,records=[dict(layout="mismatch",local_greedy_token=5,recorded_sampled_token=4)])
        r=validate(a,m)
        self.assertEqual(r["token_agreement"],0)
        self.assertFalse(r["checkpoint_equivalence_established"])


if __name__=="__main__":
    unittest.main()
