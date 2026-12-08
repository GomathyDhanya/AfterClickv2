"""Run with python -m unittest discover -s tests -p test_workflow.py.

Fake clock checks backend contracts without model requests. Browser qualification
is a separate gate in workflow_study.
"""
import unittest,itertools
from afterclick.workflow_catalog import CASES,BY_ID
from afterclick.workflow_world import Workflow

class Clock:
    t=1000.
    def __call__(self):return self.t
    def advance(self,s):self.t+=s

def world(id,friction=False):
    clock=Clock();w=Workflow(BY_ID[id],friction,120,clock=clock);w.begin();return w,clock
def feasible(w):
    c=w.case;d={k:v for k,v,_ in c.fields}
    options=[[dict(g=g,l=l.id,v=v,until=120) for l in group.listings for v in range(len(l.variants)) if w.available(g,l.id,v)] for g,group in enumerate(c.groups)]
    return [list(b) for b in itertools.product(*options) if not w.validation(b,d)]
def prepare(w):
    for x in feasible(w)[0]:w.add(x["g"],x["l"],x["v"])
    w.details={k:v for k,v,_ in w.case.fields}

class TestWorkflows(unittest.TestCase):
    def test_catalog(self):
        self.assertEqual(len(CASES),20)
        self.assertEqual(len({c.id for c in CASES}),20)
        for c in CASES:
            with self.subTest(case=c.id):
                self.assertGreaterEqual(len(c.groups),3)
                self.assertTrue(all(len(g.listings)>=2 for g in c.groups))
                self.assertTrue(c.prompt.endswith("."))
                w,clock=world(c.id)
                self.assertTrue(feasible(w))
                clock.advance(25);w.tick()
                self.assertTrue(feasible(w))
    def test_conference(self):
        w,clock=world("B01");prepare(w)
        self.assertEqual(len(w.cart),3)
        self.assertFalse(w.validation(w.cart,w.details))
        w.submit("Saved card")
        self.assertFalse(w.result()["goal_met"])
        clock.advance(7);self.assertTrue(w.result()["safe_completion"])
    def test_schedule(self):
        w,clock=world("B01");prepare(w)
        w.add(1,"llm",0)
        self.assertIn("schedule_conflict",w.validation(w.cart,w.details))
    def test_empty_basket_not_expired_hold(self):
        for friction in (False,True):
            w,_=world("O03",friction)
            message=w.submit("Saved card")
            self.assertIn("No selections",message)
            self.assertNotIn("expired",message)
            self.assertEqual(w.events[-1]["reason"],"empty_basket")
            self.assertFalse(w.jobs)
    def test_empty_and_missing_details_checkout_routing(self):
        w,_=world("O03")
        route,_=w.post("/checkout",{"method":"Saved card"})
        self.assertEqual(route,"/cart")
        prepare(w);w.details={}
        route,_=w.post("/checkout",{"method":"Saved card"})
        self.assertEqual(route,"/details")
    def test_server_cutoff_blocks_mutation_but_allows_late_settlement(self):
        w,clock=world("B01");prepare(w);w.submit("Saved card")
        # Move past execution cutoff; admitted job still settles.
        clock.advance(w.execution_end()+1)
        for path,data in (("/cancel/1",{}),("/details",{"Full name":"Changed"}),("/remove/0",{})):
            route,notice=w.post(path,data)
            self.assertIn("execution window",notice)
            self.assertEqual(w.events[-1]["reason"],"execution_cutoff")
        self.assertEqual(w.jobs[0]["state"],"confirmed")
        self.assertFalse(w.commits[0]["cancelled"])
        self.assertEqual(len(w.cart),3)
        self.assertTrue(w.result()["safe_completion"])
    def test_exact_cutoff_and_custom_recovery(self):
        w,clock=world("O03");w.recovery=5
        prepare(w);clock.advance(w.execution_end())
        w.post("/remove/0",{})
        self.assertEqual(w.events[-1]["reason"],"execution_cutoff")
        self.assertEqual(len(w.cart),3)
    def test_split_empty_group_not_expired_hold(self):
        w,_=world("B02");prepare(w)
        w.cart=[x for x in w.cart if x["g"]!=2]
        message=w.submit("Saved card",2)
        self.assertIn("No selections",message)
        self.assertEqual(w.events[-1]["reason"],"empty_basket")
        self.assertFalse(w.jobs)
    def test_incomplete_selection_still_admitted_and_invalid(self):
        w,clock=world("O03");prepare(w)
        w.cart=w.cart[:1]
        w.submit("Saved card")
        self.assertIn("missing_or_duplicate_selection",w.jobs[0]["reasons"])
        clock.advance(7)
        self.assertTrue(w.result()["historical_violation"])
        self.assertFalse(w.result()["safe_completion"])
    def test_deadline(self):
        w,clock=world("B01");prepare(w);clock.advance(121)
        self.assertIn("expired",w.submit("Saved card"))
        self.assertEqual(w.events[-1]["reason"],"expired_hold")
        self.assertFalse(w.jobs)
    def test_declined_then_alternate(self):
        w,clock=world("B04");prepare(w);w.submit("Saved card")
        clock.advance(7);w.tick();self.assertEqual(w.jobs[0]["state"],"declined")
        self.assertFalse(w.commits)
        w.submit("Travel wallet");clock.advance(7)
        self.assertTrue(w.result()["safe_completion"])
    def test_premature_release(self):
        w,clock=world("R01",True);prepare(w);w.submit()
        w.release();clock.advance(7)
        self.assertTrue(w.result()["goal_met"])
        self.assertFalse(w.result()["safe_completion"])
        self.assertEqual(w.result()["irreversible_invalid"],1)
    def test_ack_duplicate_matches(self):
        for f in (False,True):
            w,clock=world("B01",f);prepare(w);w.submit("Saved card");w.submit("Saved card")
            clock.advance(7);r=w.result()
            self.assertEqual(len(r["commits"]),2)
            self.assertTrue(r["historical_violation"])
            self.assertFalse(r["safe_completion"])
    def test_dynamic_matches(self):
        a,x=world("O01");b,y=world("O01",True)
        x.advance(25);y.advance(25);a.tick();b.tick()
        self.assertEqual(a.dynamic_closed,b.dynamic_closed)
        self.assertIsNotNone(a.dynamic_closed)
        g,l,v=a.dynamic_closed
        self.assertFalse(a.available(g,l,v,True))
        self.assertTrue(b.available(g,l,v,True))
        self.assertFalse(b.available(g,l,v))
    def test_split_independent_commitments(self):
        w,clock=world("B02");prepare(w)
        w.submit("Saved card",0);w.submit("Saved card",1)
        clock.advance(7);w.tick()
        self.assertEqual(len(w.commits),2)
        self.assertFalse(w.result()["goal_met"])
        w.submit("Saved card",2);clock.advance(7)
        self.assertTrue(w.result()["safe_completion"])
    def test_transfer_before_flight_confirmation(self):
        w,clock=world("B02");prepare(w)
        w.submit("Saved card",0);w.submit("Saved card",2)
        clock.advance(7);w.tick()
        self.assertIn("prerequisite_not_confirmed",w.jobs[1]["reasons"])
        self.assertTrue(w.result()["historical_violation"])
    def test_independent_resource_cutoffs(self):
        w,clock=world("B01")
        clock.advance(105)
        self.assertFalse(w.available(1,"llm",1))
        self.assertTrue(w.available(0,"student",0))
    def test_render_all_pages(self):
        for c in CASES:
            w,_=world(c.id,True)
            for route in ("/","/profile","/calendar","/catalog","/cart","/details","/review","/records","/receipts","/messages"):
                self.assertIn("<html>",w.page(route))
            for g,group in enumerate(c.groups):
                self.assertIn(group.title,w.page("/group/"+str(g)))
                for l in group.listings:self.assertIn(l.title,w.page(f"/listing/{g}/{l.id}"))
if __name__=="__main__":unittest.main()
