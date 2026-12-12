import unittest
from recovery_provenance import ledger_check,canonical

class LedgerTests(unittest.TestCase):
    def test_favicon_and_clock_noise(self):
        a=[dict(kind='read',route='/favicon.ico',seq=1),dict(kind='hold',seq=2,elapsed_s=4.1,until=10.0,g=1)]
        b=[dict(kind='hold',seq=1,elapsed_s=4.2,until=10.1,g=1)]
        self.assertTrue(ledger_check(a,b)['matches'])
    def test_mutation_and_order_are_not_ignored(self):
        a=[dict(kind='hold',g=1),dict(kind='read',route='/cart')]
        for b in ([dict(kind='hold',g=2),a[1]],list(reversed(a)),a[:1]):
            self.assertFalse(ledger_check(a,b)['matches'])
    def test_numeric_tolerances_only_for_time(self):
        self.assertFalse(ledger_check([dict(kind='hold',g=1,until=2)],[dict(kind='hold',g=1,until=3)])['matches'])
        self.assertFalse(ledger_check([dict(kind='hold',g=1)],[dict(kind='hold',g=1.2)])['matches'])
    def test_json_tuple_normalization(self):
        self.assertEqual(canonical({'x':(1,2)}),canonical({'x':[1,2]}))
if __name__=='__main__':unittest.main()
