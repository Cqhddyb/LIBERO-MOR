"""Only synthetic choices, timing and traces; never read a study in progress."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit476 as audit
from test_support476 import fixture, q, score, card


class Independent(unittest.TestCase):
    def test_decimal_progress(self):
        rows = [[0]*18 for _ in range(146)]
        for r in range(4):
            k = 4*(r//2)
            for x,y in [(39000,52000),(38999,52000),(39001,52000),(-65000,-65000)]:
                sign = 1 if r in (0,3) else -1
                line = [150000,200000]
                rows[124][k:k+2] = [5000,1000]
                rows[145][k:k+2] = [5000+sign*x,1000+sign*y]
                seen = audit.displacement(rows,line,r)
                self.assertEqual(seen['reached'],x>=39000)
                self.assertEqual(seen,card.progress(rows,r,line))

    def test_blind_pairing(self):
        plan,groups,doc,frames = fixture()
        _,jobs = q.prepare(plan,groups,doc,frames)
        replies = [dict(header=j['header'],ns=i+1,wait_ns=1000,value=i%3==0) for i,j in enumerate(jobs)]
        cases = audit.rebuild(plan,groups,doc,jobs,replies)
        self.assertEqual(len(cases),32)
        self.assertIn('harms n/a',score.text_card(audit.recount(cases)))
        replies[0],replies[1] = replies[1],replies[0]
        with self.assertRaises(ValueError):
            audit.rebuild(plan,groups,doc,jobs,replies)

    def test_opportunities_and_clocks(self):
        centers, replies = [], {}
        for i in (1,6,8,15):
            for role in range(4):
                for dose in (2,9):
                    n = len(centers)
                    truth = (n+n//4)%3==0
                    arms = [dict(strict=ok,tolerant=ok or n%3==0,nominal20=n%5!=1) for ok in (n%2==0,n%4<2)]
                    centers.append(dict(start=i,role=role,lost=dose,progress=dict(um=70000 if truth else 40000,
                                        reached=truth),branches=arms,physical_difference=n!=0))
                    for p in (True,False):
                        replies[n,p] = dict(value=n%3==int(p),ns=350000000,wait_ns=350000000+n%2)
        primary, ledger = score.evaluate(centers,replies)
        self.assertEqual(audit.recount(ledger),primary)
        self.assertEqual(primary['results']['at_least']['roundtrip_in_time'],16)
        with self.assertRaises(ValueError):
            audit.recount(ledger[:-1])


if __name__=='__main__':
    unittest.main()
