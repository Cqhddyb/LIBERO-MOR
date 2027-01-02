from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
from vla_diag_atlas_object_roles import Trial, direction, status, summarize

OK = (0,0.0,0.0)
A = Trial('apple','plate','banana',True,True,True,OK)
B = Trial('banana','plate','apple',True,True,True,OK)


class CrossRole(unittest.TestCase):
    def test_same_body_not_same_episode(self):
        # B is not gripped on request B. A is disturbed on that very request.
        b = replace(B,grip=False,strict=False,tolerant=False,other_cost=(4,20,0))
        row = direction(A,b)
        self.assertTrue(row['same_episode'])
        self.assertFalse(row['grip_and_spared'])
        r = summarize([(A,b)])
        self.assertEqual(r['role_cells'],dict(both=0,left_only=1,right_only=1,neither=0))
        self.assertEqual(r['local_vs_reciprocal']['left_only'],1)
        self.assertIsNone(r['both_spared_given_both_gripped']['rate'])

    def test_same_marginals_opposite_assignment(self):
        # Swapping the disturbed body keeps both grip and restraint totals fixed.
        fail = replace(B,grip=False,strict=False,tolerant=False)
        a = replace(A,other_cost=(0,14,0),tolerant=False)
        b = replace(fail,other_cost=(0,14,0))
        x,y = [summarize([v]) for v in ((a,fail),(A,b))]
        self.assertEqual([x['one'][z] for z in ('grip','spared')],[1,1])
        self.assertEqual([y['one'][z] for z in ('grip','spared')],[1,1])
        self.assertEqual((x['one']['grip_and_spared'],y['one']['grip_and_spared']),(1,0))
        self.assertEqual(x['local_vs_reciprocal']['right_only'],1)

    def test_no_motion_no_credit(self):
        rows = [replace(x,grip=False,strict=False,tolerant=False) for x in (A,B)]
        r = summarize([rows])
        self.assertEqual(r['one']['spared'],2)
        self.assertEqual(r['one']['grip_and_spared'],0)
        self.assertIsNone(r['spared_given_grip']['rate'])

    def test_per_body_only(self):
        b = replace(B,tolerant=False,other_cost=(2,10,10))
        r = summarize([(A,b)])
        self.assertEqual(r['both']['grip_and_spared'],1)
        self.assertEqual(r['one']['grip_and_brief_within'],1)
        self.assertEqual(r['both']['tolerant'],0)
        self.assertEqual(r,summarize([(b,A)]))

    def test_thresholds(self):
        self.assertEqual(status((0,10+1e-10,10)),('none','within'))
        self.assertEqual(status((1,10,10)),('brief','within'))
        self.assertEqual(status((2,10,10+1e-7)),('brief','outside'))
        self.assertEqual(status((3,0,0)),('long','within'))
        self.assertEqual(status((0,30,0)),('none','outside'))
        self.assertEqual(status((30,0,180)),('long','outside'))

    def test_reject_missing(self):
        for xyz in [(False,0,0),(-1,0,0),(281,0,0),(1,0,None),(1,float('nan'),0),(1,0,181)]:
            with self.assertRaises(ValueError):
                status(xyz)
        for pairs in ([],[(A,)],[(A,A)],[(A,replace(B,other='cup'))],[(A,replace(B,receiver='tray'))],
                      [(A,replace(B,grip=None))]):
            with self.assertRaises(ValueError):
                summarize(pairs)


if __name__=='__main__':
    unittest.main()
