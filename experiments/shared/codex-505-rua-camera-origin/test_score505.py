from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import score505 as scoring
import audit505


class Lookup(unittest.TestCase):
    def test_correspondence(self):
        leaders = {'local':(0,1),'same_bytes':(0,1),'exchange':(1,0),'light_first':(0,0),'heavy_first':(1,1)}
        for arm,roles in leaders.items():
            for i in range(32):
                a,b,c=scoring.src.assignment(arm,i)
                self.assertEqual((a//2,b//2,c//2),(i//2,)*3)
                self.assertEqual(a!=i,arm=='same_bytes')
                self.assertEqual((b%2,c%2),(roles[i%2],)*2)
        for i in (-1,32,False,1.5):
            with self.assertRaises(ValueError):
                scoring.src.assignment('local',i)

    def test_bound_is_not_score(self):
        points=[dict(branches=[dict(strict=a),dict(strict=b)]) for a,b in
                [(True,False),(False,True),(False,False),(True,True)]]
        self.assertEqual(scoring.bound(points, 'abcd'),dict(maximum=3,distinct=4,conflicting=0))
        self.assertEqual(scoring.bound(points, 'aabc'),dict(maximum=2,distinct=3,conflicting=1))

    def test_independent_recount_and_mutations(self):
        evidence=audit505.decisions()
        reference=scoring.read(HERE/'report.json')
        audit505.audit(reference,evidence)
        for field in ('origin','identity','action','evidence','claim'):
            obj=deepcopy(reference)
            arm=obj['arms']['exchange']
            if field=='origin':
                obj['arms']['same_bytes']['guard']['wrong_origin']=0
            elif field=='identity':
                arm['packet_limit']['less_than']['maximum']=16
            elif field=='action':
                arm['offline']['rgb']['strict']['hits']=24
            elif field=='evidence':
                arm['ledger']=obj['arms']['light_first']['ledger']
            else:
                obj['online_score']=32
            with self.subTest(case=field), self.assertRaises((ValueError,AssertionError,RuntimeError)):
                audit505.audit(obj,evidence)
