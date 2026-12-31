"""Synthetic qualification and judge attacks. No reset, assets or model needed."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read398 import group, screen, task, VIEWS

GAPS = [90000, -90000]


def trace(reference=0, t=10):
    rows = []
    for k in range(1, 281):
        r = [0]*16
        r[14] = 7
        if k >= t:
            r[8], r[15] = -GAPS[reference], 1 << reference
        if k == t:
            r[12], r[13] = 4, 48
        rows.append(r)
    return rows


def score(r, j=0):
    return task.score(r, GAPS, j)


class TestChoice(unittest.TestCase):
    def test_unchanged_mover_and_balanced_directions(self):
        self.assertEqual(len({key for i in range(64) for key in group(i)['keys']}), 192)
        counts = Counter()
        for i in range(64):
            for j in (0,1):
                job,_ = task.generate(i,j)
                self.assertEqual(job['atoms'][j][1], job['items'][2]+'_1')
                side = job['zones_mm'][f'end_{j}'][0] > -105
                counts[tuple(job['semantic']),side] += 1
        self.assertEqual(Counter(counts.values()), Counter({8:16}))
        for i,j in ((True,0),(-1,0),(64,0),(0,2),(0,False)):
            with self.assertRaises(ValueError):
                task.generate(i,j)

    def test_relabel_never_moves_the_object(self):
        for j in (0,1):
            rows = trace(j)
            own, wrong = score(rows,j), score(rows,1-j)
            for metric in ('strict','released20','relation20','nominal20','low_impact'):
                self.assertTrue(own[metric])
                self.assertFalse(wrong[metric])
            self.assertEqual((own['first_mask'],own['bilateral_ticks'],own['first_strict20']), (4,1,30))
            self.assertEqual(abs(wrong['final_gap_um']),180000)
            self.assertEqual(rows,trace(j))

    def test_both_references_are_protected(self):
        for j in (0,1):
            for obj in (0,1):
                r = trace(j)
                for k in range(3):
                    r[k][12], r[k][13] = 1 << obj, 3 << (2*obj)
                    s = score(r,j)
                    self.assertEqual(s['low_impact'], k<2)
                    self.assertFalse(s['strict'])
                    self.assertEqual((s['bilateral_ticks'], s['first_mask'], s['other_first']), (1,1<<obj,True))
                r = trace(j)
                r[11][4*obj] = 10001
                self.assertFalse(score(r,j)['low_impact'])

    def test_nominal_is_not_achievement(self):
        r = trace(t=290)
        for row in r:
            row[15] = 1
        self.assertTrue(score(r)['nominal20'])
        self.assertFalse(score(r)['strict'] or score(r)['relation20'])
        r = trace()
        r[9][12:14] = [0,0]
        self.assertTrue(score(r)['released20'])
        self.assertFalse(score(r)['strict'])

    def test_loss_and_window(self):
        for col,v in ((14,6),(14,3),(12,4),(9,20001),(8,-69000)):
            r = trace()
            r[-20][col] = v
            self.assertTrue(score(r)['lost_at_end'])
            self.assertFalse(score(r)['strict'])
        r = trace()
        r[-21][14] = 3
        self.assertTrue(score(r)['strict'] and score(r)['ever_lost'])

    def test_pose_and_guardbands(self):
        for col,v in ((10,5001),(11,10001),(3,10001),(7,10001)):
            r = trace()
            r[6][col] = v
            self.assertFalse(score(r)['safe'] or score(r)['low_impact'])
        self.assertTrue(score(trace(t=260))['strict'])
        self.assertFalse(score(trace(t=261))['strict'])

    def test_reject_corrupt_rows(self):
        for g in ([69999,-90000],[90000,90000],[90000,-120001]):
            with self.assertRaises(ValueError):
                task.score(trace(),g,0)
        for k,v in ((15,3),(15,4),(13,1),(4,True),(12,9)):
            r = trace()
            r[-1][k] = v
            with self.assertRaises(ValueError):
                score(r)
        with self.assertRaises(ValueError):
            score(trace()[:-1])
        with self.assertRaises(ValueError):
            score(trace(),False)

    def test_matched_observations(self):
        p = dict(start=dict(reset='a'*64, end='b'*64, gaps_um=list(GAPS), sides_um=[140000,-140000], surface=True,
                            contact=False, initial_zone=False, angle_mdeg=0, shift_um=0), pixels=[12]*3,
                 mask='c'*64, rgb=dict(zip(VIEWS, ['1'*64,'2'*64])))
        q = deepcopy(p)
        self.assertEqual(screen([p,q]), [])
        q['rgb'][VIEWS[1]] = '3'*64
        self.assertEqual(screen([p,q]), ['unequal_'+VIEWS[1]])
        q['start']['gaps_um'][1] = -69000
        with self.assertRaises(ValueError):
            screen([p,q])
        self.assertEqual(screen([q,deepcopy(q)]), ['gaps'])


if __name__ == '__main__':
    unittest.main()
