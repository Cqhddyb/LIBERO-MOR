"""No remote services. Check interpretation, support and polarity on made-up rows."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import probe461 as a


def fixture():
    rows,values = [],{}
    for i in range(4):
        for c in a.MODES:
            m = {k:a.digest([i,c,k]) for k in a.CELLS}
            orig = 'P-' if i%2 else 'P+'
            rows.append(dict(pair=str(i//2),side=i%2,request=str(i),condition=c,original=orig,
                             mapping=m,answer=orig=='P+',dx_um=10_000 if c=='clean' else -9999,
                             options=dict(keep=c=='clean',long=c=='half')))
            for k in a.CELLS:
                if k!=orig:
                    values[m[k]] = k.endswith('+') if k[0]=='P' else (k.endswith('+')==(c=='clean'))
    return rows,values


class Cross(unittest.TestCase):
    def setUp(self):
        self.rows,self.ans = fixture()

    def test_perfect_fc_and_keep(self):
        s = a.tally(self.rows,self.ans)
        self.assertEqual((s['reused'],s['new']),(8,24))
        self.assertEqual(s['cells']['P+']['harm'],[0,4])
        self.assertEqual(s['cells']['P-']['rescue'],[0,4])
        self.assertEqual(s['cells']['F+']['rescue'],[4,4])
        self.assertEqual(s['cells']['F-']['strict_lookup'],8)
        self.assertEqual(s['paired']['F'],dict(switched=0,both_wordings=8,both_conditions=4,whole_start=2))
        self.assertEqual(s['paired']['P']['both_conditions'],0)
        self.assertEqual(s['transitions'],dict(both=8,gained=8,lost=0,neither=0))
        self.assertEqual(s['rule10mm'],dict(clean=4,half=4))

    def test_constant_true_is_not_invariant(self):
        s = a.tally(self.rows,dict.fromkeys(self.ans,True))
        self.assertEqual(s['paired']['F'],dict(switched=8,both_wordings=0,both_conditions=0,whole_start=0))
        self.assertEqual(s['cells']['F-']['harm'],[4,4])
        self.assertEqual(s['cells']['F-']['rescue'],[4,4])
        self.assertEqual(s['cells']['F+']['long'],0)

    def test_one_reversal(self):
        self.ans[self.rows[-1]['mapping']['F+']] = True
        s = a.tally(self.rows,self.ans)
        self.assertEqual(s['paired']['F'],dict(switched=1,both_wordings=7,both_conditions=3,whole_start=1))

    def test_incomplete_or_unmatched(self):
        self.assertRaises(ValueError,a.tally,self.rows[:-1],self.ans)
        for k,v in [('request','other'),('answer',1),('mapping',self.rows[1]['mapping']),
                    ('condition','half'),('options',dict(keep=False,long=False))]:
            rows = deepcopy(self.rows)
            rows[0][k]=v
            self.assertRaises(ValueError,a.tally,rows,self.ans)
        key = self.rows[0]['mapping']['P+']
        for bad in (dict(self.ans,extra=False),dict(self.ans,**{key:True}),
                    dict(self.ans,**{next(iter(self.ans)):1}),{}):
            self.assertRaises(ValueError,a.tally,self.rows,bad)

    def test_only_statement_changes(self):
        q = dict(instruction='move the object',observation={'dx_um':-13_203})
        parts = [a.question(q,c).splitlines() for c in a.CELLS]
        self.assertEqual(len({tuple(p[:2]+p[3:]) for p in parts}),1)
        self.assertEqual(len({p[2] for p in parts}),4)
        self.assertEqual(parts[3][2].replace('will not be','will be'),parts[2][2])
        self.assertTrue(all('13.203 mm' in p[1] for p in parts))
        self.assertRaises(ValueError,a.question,q,'other')

    def test_history_blocked(self):
        old = a.history()
        self.assertEqual(len(old['header']),612)
        for phase in a.old.PHASES:
            for k in a.read(a.PREV/'live.json')['calls'][phase]:
                self.assertRaises(ValueError,a.old.lift.register,old,k)


if __name__=='__main__':
    unittest.main()
