from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from afterclick.contrasts import diagnostics
from afterclick.analyze import decision_evidence

class AnalysisTests(unittest.TestCase):
    def test_matched_recovery_and_interaction(self):
        base=dict(valid=True,cohort='test',source='a',delay=8,pace=1,block=1,
                  exposed=True,goal_met=True,wrong_commitment=False,missed_window=False,checks=1)
        rows=[dict(base,rq='rq2',window=20,feedback=f,path=f,second_reserved=f!='friction',
                   checks_before_second=3 if f=='friction' else 0) for f in ('clean','delay','friction')]
        rows[-1]['missed_window']=True
        for w in [12,None]:
            for s in ['ordinary','aware']:
                r=dict(base,rq='rq4',window=w,strategy=s,relation='independent',outcome='success')
                r['goal_met']=s=='aware' or w is None
                rows.append(r)
        screens,contrasts=diagnostics(rows)
        self.assertTrue(screens[0]['trace_review_candidate'])
        self.assertEqual(next(r for r in contrasts if r['metric']=='goal_met')['difference_in_differences'],1)
        incomplete=[r for r in rows if r.get('strategy')!='aware' and r.get('feedback')!='delay']
        self.assertEqual(diagnostics(incomplete),([],[]))

    def test_late_receipt_cannot_authorize_earlier_commit(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'observations').mkdir()
            (root/'browser_events.jsonl').write_text('{"kind":"action_start","monotonic_ns":1000,"observation_id":"01"}\n'
                                                     '{"kind":"action_start","monotonic_ns":5000,"observation_id":"02"}\n')
            (root/'observations/01.txt').write_text('Payment processing.')
            (root/'observations/02.txt').write_text('Morning payment declined.')
            result=dict(events=[dict(action='reserve',effect='accepted',time=.000002)])
            self.assertFalse(decision_evidence(root,result,'fallback'))
