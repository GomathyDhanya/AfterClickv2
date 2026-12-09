import unittest
from afterclick.interpretability.trajectory_analysis import common_prefix, summarize, metrics_names

class TrajectoryAnalysisTests(unittest.TestCase):
    def test_prefix_requires_valid_matching_actions(self):
        action={"action":"button","name":"Submit"}
        a={"action":action,"protocol_error":False}
        b={"action":action,"protocol_error":True}
        c={"action":None,"protocol_error":False}
        self.assertEqual(common_prefix([a,a],[a,b]),1)
        self.assertEqual(common_prefix([a,c],[a,c]),1)
        self.assertEqual(common_prefix([a,a],[a]),1)

    def test_same_failure_can_hide_different_harm(self):
        rows=[]
        for low,high in [(1,8),(3,1),(0,0)]:
            r={f"{side}_{m}":0 for side in ("low","high") for m in metrics_names}
            r.update(low_invalid=low,high_invalid=high,low_risky=low,high_risky=high)
            rows.append(r)
        summary=summarize(rows)
        self.assertEqual(summary["both_failed"],3)
        self.assertEqual(summary["high_invalid"]-summary["low_invalid"],5)
        self.assertEqual(summary["more_invalid"],1)
        self.assertEqual(summary["less_invalid"],1)

if __name__=="__main__":
    unittest.main()
