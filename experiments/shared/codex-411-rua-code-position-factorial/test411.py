"""Synthetic code/position contrasts, independent of any released responses."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import factor411 as a


def fixture():
    def label(ok):
        return dict(strict=ok,low_impact=ok,opposite=False,ever_lost=False,lost_at_end=False,protected=False)
    rows = []
    groups = {o:[] for o in a.ORDERS}
    for c,side in product(a.q.CONDITIONS,(0,1)):
        k = a.digest([c,side])
        rows.append(dict(pair='synthetic',side=side,condition=c,keep=label(c=='clean'),retry=label(c=='stall'),
                         observation=dict(packets=['a'*64,k])))
        for order,mapping in a.CELLS:
            value = (c=='stall')==(mapping=='true_retry')
            groups[order].append(dict(decision=k,mapping=mapping,value=value))
    return rows,groups


class Factorial(unittest.TestCase):
    def test_classify(self):
        targets = {'1010':'retry','0101':'keep','1111':'true','0000':'false','1100':'top','0011':'bottom'}
        for bits,label in targets.items():
            self.assertEqual(a.signature([x=='1' for x in bits]),label)
        self.assertEqual(Counter(map(a.signature,product([True,False],repeat=4))),Counter(targets.values())+Counter(mixed=10))
        for invalid in ([True]*3,[False]*5,[False,False,0,False]):
            with self.assertRaises(ValueError):
                a.signature(invalid)

    def test_two_lines_only(self):
        for m in a.q.MAPS:
            text = a.q.prompt('press the switch','rgb_dx',m,17003)
            image = a.switch(text)
            self.assertEqual(a.switch_back(image),text)
            lines = text.split('\n')
            self.assertEqual(image.split('\n'),lines[:3]+[lines[4],lines[3],lines[5]])
            with self.assertRaises(ValueError):
                a.switch(image)

    def test_correct_requests(self):
        rows,groups = fixture()
        groups['false_first'].reverse()
        r = a.analyze(rows,groups)
        self.assertEqual(r['robust'],dict(decisions=4,selective=2,starts=1))
        self.assertEqual(r['kinds'],dict(keep=2,retry=2))
        self.assertFalse(any(r['actions_changed_by_line'].values()))
        self.assertFalse(any(r['actions_changed_by_mapping'].values()))
        for o,m in a.CELLS:
            s = r['cells'][o][m]['physical']
            self.assertEqual(s['stall']['rescue'],[2,2])
            self.assertEqual(s['clean']['damage'],[0,2])

    def test_position_not_code(self):
        rows,groups = fixture()
        for o,g in groups.items():
            for x in g:
                x['value'] = o=='true_first'
        r = a.analyze(rows,groups)
        self.assertEqual(r['earlier_true_twice'],dict(top=4))
        self.assertEqual(r['actions_changed_by_line'],dict.fromkeys(a.q.MAPS,4))
        self.assertEqual(r['actions_changed_by_mapping'],dict.fromkeys(a.ORDERS,4))
        self.assertFalse(any(r['robust'].values()))

    def test_no_partial_or_duplicate_answers(self):
        for case in range(5):
            rows,groups = fixture()
            g = groups['false_first']
            if case==0:
                g.pop()
            elif case==1:
                g[-1] = g[0]
            elif case==2:
                g[1]['value'] = 1
            elif case==3:
                rows[1] = rows[0]
            else:
                g[0]['mapping'] = 'other'
            with self.assertRaises(ValueError):
                a.analyze(rows,groups)


if __name__=='__main__':
    unittest.main()
