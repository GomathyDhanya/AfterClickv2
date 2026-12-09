import csv
import itertools
import tempfile
import unittest
from pathlib import Path
from afterclick.interpretability.statistics import FACTORS, analyze


class StatisticsTests(unittest.TestCase):
    def test_balanced_cluster_contrasts(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"episodes.csv"
            rows=[]
            for t,c in itertools.product(range(20),itertools.product(*FACTORS.values())):
                r=dict(task=str(t),**dict(zip(FACTORS,c)))
                r.update(safe=int(c[0]=="guided"),confirmed_invalid=int(c[3]=="friction"),
                         risky_admissions=0,protocol_errors=0)
                rows.append(r)
            def write(rs):
                with p.open("w",newline="") as f:
                    w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader();w.writerows(rs)
            write(rows)
            results=analyze(p,1000)
            r=next(r for r in results if r["contrast"]=="guided minus natural")
            self.assertEqual((r["estimate"],r["ci_low"],r["ci_high"]),(100,100,100))
            write(rows[:-1])
            with self.assertRaises(ValueError):
                analyze(p,1000)
