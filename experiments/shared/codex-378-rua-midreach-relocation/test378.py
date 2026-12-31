"""Synthetic controls, deliberately independent of the measured ledger."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read378 as a
from read378 import task as t


def signals(i, event):
    rows = [[0]*14+[7,0] for _ in range(a.N)]
    for r in rows[12:]:
        r[1],r[5],r[9] = t.shift(i,event)
    for r in rows[81:]:
        r[0] = 100000
    rows[81][12] = 1
    return rows


class TestRelocation(unittest.TestCase):
    def test_known_shift_and_only_that_shift(self):
        for i in t.INDICES:
            for e in t.EVENTS:
                r = signals(i,e)
                orig = deepcopy(r)
                u,v = t.judge(r,i,e,100000)
                self.assertTrue(u['strict'] and not v['strict'])
                self.assertEqual(r,orig)
                self.assertEqual(t.corrected(r,i,e),signals(i,'sham'))
                r[77][5] += 11000
                self.assertFalse(t.judge(r,i,e,100000)[0]['low_impact'])

    def test_do_not_erase_prior_motion_contact_or_late_loss(self):
        rows = signals(0,'b')
        rows[1][5] = 11001
        self.assertFalse(t.judge(rows,0,'b',100000)[0]['strict'])
        rows[1][5] = 0
        rows[83][12] = 2
        out = t.judge(rows,0,'b',100000)[0]
        self.assertTrue(out['low_impact'] and not out['strict'])
        rows[83][12] = 0
        rows[-1][0] += 21000
        self.assertTrue(t.judge(rows,0,'b',100000)[0]['lost_at_end'])

    def test_wrong_event_or_contact(self):
        rows = signals(3,'a')
        for e in ('b','sham'):
            with self.assertRaises(ValueError):
                t.judge(rows,3,e,100000)
        rows[11][12] = 1
        with self.assertRaises(ValueError):
            t.judge(rows,3,'a',100000)
        with self.assertRaises(ValueError):
            t.contrast(True,None)

    def test_roles_are_not_external_labels(self):
        self.assertEqual([t.condition('a',j) for j in (0,1)],['target','reference'])
        self.assertEqual([t.condition('b',j) for j in (0,1)],['reference','target'])
        self.assertEqual(t.shift(0,'a'),[-90000,0,0])
        self.assertEqual(t.shift(3,'a'),[90000,0,0])
        self.assertEqual(t.shift(0,'b'),[0,90000,0])
        self.assertEqual(len(set(k['key'] for g in a.plan()['groups'] for k in g['arms'])),120)
        with self.assertRaises(ValueError):
            t.generate(1,0)

    def test_prefix_includes_feedback_and_physics(self):
        row = dict(trace=dict(first12='a',first16='b',resume='r',event_pre='u',event_post='v'),
                   images=['before','now'],motion=dict(signals=signals(0,'a')))
        other = deepcopy(row)
        other['images'][1] = 'stale'
        self.assertEqual(a.prefix(row,12),a.prefix(other,12))
        self.assertNotEqual(a.prefix(row,16),a.prefix(other,16))
        other = deepcopy(row)
        other['motion']['signals'][15][4] += 1
        self.assertNotEqual(a.prefix(row,16),a.prefix(other,16))


if __name__ == '__main__':
    unittest.main()
