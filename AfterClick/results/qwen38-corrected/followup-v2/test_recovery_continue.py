import unittest,copy,time
from recovery_continue import additions,edit_request,history_cycles,ARMS
from restore_preflight import Clock
class ContinuationTests(unittest.TestCase):
    def test_arm_only_changes_text(self):
        p={'messages':[{'role':'system','content':'system'},{'role':'user','content':[{'type':'text','text':'prompt'},{'type':'image_url','image_url':{'url':'data:image/png;base64,abcd'}}]}],'temperature':0}
        a=additions([('0016','- text: team@example.test\n- link: Unrelated')],'team@example.test')
        self.assertEqual(set(a),set(ARMS))
        for arm,extra in a.items():
            q=edit_request(p,extra);self.assertEqual(q==p,arm=='control')
            self.assertEqual(q['messages'][-1]['content'][1],p['messages'][-1]['content'][1])
            q['messages'][-1]['content'][0]['text']='prompt';self.assertEqual(p,q)
        self.assertNotIn('team@example.test',a['distractor']);self.assertIn('team@example.test',a['historical_evidence'])
    def test_history(self):
        c=[dict(role='user'),dict(role='assistant'),dict(role='tool')]
        self.assertEqual(history_cycles(c*8),[c]*8)
        with self.assertRaises(AssertionError):history_cycles(c*9)
    def test_live_clock(self):
        c=Clock();c.set(100);c.resume();time.sleep(.02);self.assertGreaterEqual(c(),100.02)
        with self.assertRaises(AssertionError):c.set(101)
if __name__=='__main__':unittest.main()
