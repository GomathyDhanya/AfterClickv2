import gzip
import itertools
import json
import tempfile
import unittest
from pathlib import Path

from afterclick.interpretability.behavioral import (analyze, CORRECTED, V6, V7,
    STYLES, MODES, VIS, FRICTION, DEADLINES)
from afterclick.interpretability.collect import read_jsonl
from afterclick.interpretability.replay import pilot_rows
from afterclick.workflow_catalog import BY_ID


def fixture():
    rows=[]
    for t,s,m,v,f,d in itertools.product(BY_ID,STYLES,MODES,VIS,FRICTION,DEADLINES):
        ep=f"{t}/{s}-{m}/model/{v}/1/{t}-{f}-{d}"
        rows.append(dict(episode=ep,task=t,observation_id="0001",step=0,episode_valid=True,
            episode_safe_completion=True,episode_termination="voluntary",private_states={},
            conditions=dict(prompt_style=s,thinking=m=="thinking",budget_visibility=v,friction=f=="friction",
                harness_version=V7 if t in CORRECTED else V6,model="test"),
            protocol_error=False,admissions=[],response_line=1,native_prompt_complete=True,
            action={},admission_risk=False,settled_invalid=False,irreversible_events=[]))
    manifest=dict(episode_sources={r["episode"]:r["conditions"]["harness_version"] for r in rows},
        episodes=640,retained_v6=512,replaced_v7=128,corrected_tasks=sorted(CORRECTED),
        decisions=640,safe_completions=640,safe_rate=1.0)
    return rows,manifest


class CorrectedBaselineTests(unittest.TestCase):
    def test_manifest_required_and_exact(self):
        rows,m=fixture()
        with self.assertRaises(ValueError):
            analyze(rows)
        self.assertEqual(analyze(rows,m)[3]["safe"],640)
        m["episode_sources"][rows[0]["episode"]]=V7
        with self.assertRaises(ValueError):
            analyze(rows,m)

    def test_manifest_does_not_allow_wrong_task_version(self):
        rows,m=fixture()
        rows[0]["conditions"]["harness_version"]=V7
        m["episode_sources"][rows[0]["episode"]]=V7
        with self.assertRaises(ValueError):
            analyze(rows,m)

    def test_pilot_modes_and_gzip(self):
        rows,_=fixture()
        for r in rows:
            r["admission_risk"]=r["conditions"]["friction"]
        selected=pilot_rows(rows,"admission_risk")
        self.assertEqual({(r["conditions"]["thinking"],r["admission_risk"]) for r in selected},
                         {(False,False),(False,True),(True,False),(True,True)})
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"sample.jsonl.gz"
            with gzip.open(p,"wt") as f: f.write(json.dumps(selected[0])+"\n")
            self.assertEqual(list(read_jsonl(p)),[(1,selected[0])])

    def test_probe_covariates(self):
        try:
            import numpy as np
            import sklearn
        except ImportError:
            self.skipTest("numpy/sklearn required for probe")
        from afterclick.interpretability.probe import evaluate
        rng=np.random.default_rng(42)
        groups=np.repeat(["A","B","C","D","E"],8)
        y=np.tile([0,1],20)
        result=evaluate(rng.normal(size=(40,2,4)),y,groups,controls=rng.normal(size=(40,8)))
        self.assertTrue(all(len(r["folds"])==5 for r in result))
        self.assertTrue(all("nonneural_auroc" in f for r in result for f in r["folds"]))
