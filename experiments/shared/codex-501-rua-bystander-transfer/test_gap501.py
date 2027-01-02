"""No real outcomes required. Exhaust the four binary positions at the interrupted start."""
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import sensitivity501 as s
import audit501 as a


def fixture():
    out = []
    for i in range(16):
        for noun in (0,1):
            for c in ('BU' if (i+noun)%2==0 else 'UB'):
                chosen = noun if c=='B' else 0
                match = chosen==noun
                x = dict(request=(i,noun),index=i,room=str(i//4),target=noun,selected=chosen,side=1-2*chosen,arm=c,
                         match=match,margin=1-2*chosen,actions=(i,chosen),train='X' if i%2 else 'Y',
                         **{k:match for k in s.SCORES},**{k:2 for k in s.DURATION})
                if len(out)==5:
                    x.update(dict.fromkeys(s.MISSING))
                out.append(x)
    return out


class Missing(unittest.TestCase):
    def test_joint(self):
        for x,y in product((None,False,True),repeat=2):
            f = [bool((x if x is not None else i) and (y if y is not None else j)) for i,j in product((0,1),repeat=2)]
            self.assertEqual(s.bounds([s.joined(x,y)]),[min(f),max(f)])

    def test_exhaust_incomplete_start(self):
        for choices in product((False,True),repeat=3):
            rows = fixture()
            for idx,success in zip((4,6,7),choices,strict=True):
                rows[idx]['strict'] = success
            self.assertEqual(s.summarize(rows),a.summarize(rows))
            self.assertIsNone(rows[5]['strict'])

    def test_response_not_motion(self):
        rows = fixture()
        x = s.summarize(rows)
        self.assertEqual(x['decisions'],64)
        self.assertEqual(x['physical'],63)
        self.assertEqual(x['arms']['B']['all']['both_strict'],[15,16])
        self.assertEqual(x['comparison']['strict']['net'],[15,16])
        self.assertEqual(x['arms']['B']['all']['routed'],32)
        self.assertEqual(x['arms']['U']['all']['both_routed'],0)
        self.assertIsNone(x['complete_score'])

    def test_tamper(self):
        for bad in ('move','remove','double','fill','authority','reassign'):
            r = fixture()
            if bad=='move':
                r[5],r[6]=r[6],r[5]
            if bad=='remove':
                r.pop(5)
            if bad=='double':
                r[8]['strict']=None
            if bad=='fill':
                r[5].update(dict(r[6]))
            if bad=='authority':
                r[5]['actions']='assumed'
            if bad=='reassign':
                r[6]['request']='foreign'
            with self.assertRaises(ValueError):
                s.summarize(r)

    def test_signed_distance(self):
        z = (29,511,20,39)
        rows = [['a','b',sgn] for sgn in (1,-1,1,-1)]
        mat = [[x*y for x in z] for y in z]
        for x in (10000,0,11):
            cross = [x*i for i in z]
            for name,sign in (('a',1),('b',-1),('unknown',1)):
                coef = {i:s0*sign for i,(_,_,s0) in enumerate(rows)}
                self.assertEqual(s.fit.score(rows,mat,cross,name)['margin'],a.distance(mat,cross,coef))
        with self.assertRaises(ValueError):
            a.distance(mat,cross,{0:1,1:1})


if __name__=='__main__':
    unittest.main()
