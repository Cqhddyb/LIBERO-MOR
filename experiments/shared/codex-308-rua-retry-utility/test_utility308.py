"""Small complete permutations, with no model or physics calls."""
from copy import deepcopy
from itertools import permutations
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read308 import api


def panel(n=3):
    choices, grid = {}, {}
    for i in range(n):
        for j,(g,b) in enumerate(api.AXES):
            wrong = (i+j)%2==1
            state = 'wrong_bin' if wrong else 'ready'
            tab = {}
            for a in api.judge.ARMS:
                hit = (a in ('regrasp_a','both'))==wrong and (a in ('reroute_b','both'))==(g!=b)
                tab[a] = dict(start=state,strict=hit,witnessed=hit,low_impact=False)
            grid[i,g,b] = tab
            choices[i,g,b] = dict(direct='true' if wrong else 'false',reverse='false' if wrong else 'true')
    return choices,grid


class Matched(unittest.TestCase):
    def test_precise_selection(self):
        report = api.summarize(*panel())
        self.assertEqual(report['direct'],report['reverse'])
        s = report['direct']['witnessed']['observed']
        self.assertEqual([s[k] for k in ('hold_baseline','matched','both_placements','net','rescued')],[6,12,6,6,6])
        self.assertEqual(report['direct']['low_impact']['observed']['matched'],0)

    def test_tied_reply_counts_loss_without_claiming_damage(self):
        choices,grid = panel()
        for key in choices:
            choices[key]['direct'] = 'INVALID'
        d = api.summarize(choices,grid)['direct']['strict']['observed']
        self.assertEqual((d['invalid'],d['lost_to_tie'],d['lost_to_retry'],d['net']),(12,6,0,-6))

    def test_permutation_against_all_bijections(self):
        choices,grid = panel()
        choices[next(iter(grid))]['direct'] = 'INVALID'
        r = api.summarize(choices,grid)['direct']['witnessed']['reassigned']
        brute = dict.fromkeys(r['numerators'],0)
        for order in permutations(range(3)):
            shuffled = {(s,g,b):choices[order[s],g,b] for s,g,b in choices}
            d = api.summarize(shuffled,grid)['direct']['witnessed']['observed']
            for name in brute:
                brute[name] += d[name]
        self.assertEqual({k:2*v for k,v in r['numerators'].items()},brute)
        self.assertEqual(r['denominator'],3)

    def test_no_volume_change(self):
        c,g = panel()
        for k in c:
            c[k]['direct'] = 'true'
        d = api.summarize(c,g)['direct']['witnessed']
        self.assertEqual(d['reassigned']['observed_minus_expected_numerator'],0)
        self.assertEqual(d['observed']['lost_to_retry'],6)
        self.assertEqual(d['observed']['gain'],6)

    def test_partial_or_changed_conditions(self):
        c,g = panel()
        k = next(iter(c))
        variants = []
        for n in range(6):
            a,b = deepcopy((c,g))
            if n==0:
                del a[k]
            elif n==1:
                del a[k],b[k]
            elif n==2:
                del b[k]['both']
            elif n==3:
                b[k]['keep']['witnessed'] = 1
            elif n==4:
                b[k]['both']['start'] = 'wrong_bin'
            else:
                a[k]['reverse'] = '0'
            variants.append((a,b))
        for a,b in variants:
            with self.assertRaises(ValueError):
                api.summarize(a,b)


if __name__=='__main__':
    unittest.main()
