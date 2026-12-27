import unittest
from copy import deepcopy

import exam171 as x
from exam171 import panel as p, session


def answer(word):
    return dict(version=p.VERSION,roster=x.PIN,answers=dict.fromkeys(session.keys('all'),word))


class Freshness(unittest.TestCase):
    def test_counts_and_exact_aliases(self):
        spec,_ = p.frozen()
        a,b,old = [set(spec[k]) for k in ('pilot','rest','reused')]
        self.assertEqual([len(a),len(b),len(old)], [3,57,40])
        self.assertEqual(len(a|b|old), 100)
        self.assertEqual(set(session.keys('all')),a|b|old)
        for normal,blocked in zip(spec['cells'][::2],spec['cells'][1::2],strict=True):
            left, right = normal['refs'], blocked['refs']
            self.assertEqual(len(set(left.values()) | set(right.values())), 5)
            self.assertEqual(left['old_both'], right['old_both'])
            self.assertEqual(right['old_rgb'], right['old_both'])
            self.assertEqual(right['current'],right['old_opening'])

    def test_same_rounded_value_is_not_the_same_measurement(self):
        for case in p.room.PLAN:
            if case.fault:
                _, views = p.sensors(case)
                a,b = [v['opening'] for v in views.values()]
                self.assertNotEqual(a,b)
                self.assertEqual(f'{a:.3f}',f'{b:.3f}')

    def test_timestamps_and_held_outcome(self):
        for case in p.room.PLAN:
            _,views = p.sensors(case)
            new = deepcopy(views)
            new[220]['tick'] = 240
            with self.assertRaises(ValueError):
                p.select(case,new,'old_opening')
            a,b,c,d = [p.select(case,views,m) for m in p.AGES]
            self.assertEqual((a[1],c[1]), (b[1],d[1]))
            self.assertEqual((a[2],b[2]), (c[2],d[2]))
            self.assertNotEqual(a[2],b[2])

    def test_always_retry_is_not_selective(self):
        report = x.cli.score(answer('RETRY'),session)
        for name,n in [('dev',4), ('transfer',16)]:
            for arm in report[name]['arms'].values():
                self.assertEqual(arm['appropriate_both'], p.fraction(0,n))
                self.assertEqual(arm['normal']['strict'],p.fraction(n,n))
                self.assertEqual(arm['blocked']['strict'],p.fraction(n,n))

    def test_illegal_never_means_observed_failure(self):
        report = x.cli.score(answer('INVALID'),session)
        for arm in report['transfer']['arms'].values():
            self.assertIsNone(arm['normal']['strict']['rate'])
            self.assertEqual(arm['blocked']['unobserved'],16)
            self.assertEqual(arm['responses'],{'invalid':16})
        for field in ('answers','roster','version'):
            doc = answer('RETRACT')
            if field == 'answers':
                doc[field].popitem()
            else:
                doc[field] = 'other'
            with self.assertRaises(ValueError):
                x.cli.score(doc,session)

    def test_aperture_only_control(self):
        doc = answer('INVALID')
        for k,text in p.frozen()[1].items():
            opening = float(text.split('Current gripper opening: ')[1].splitlines()[0])
            doc['answers'][k] = 'RETRACT' if opening>.9 else 'RETRY'
        r = x.cli.score(doc,session)['transfer']
        self.assertEqual([arm['appropriate_both']['n'] for arm in r['arms'].values()],[16,16,0,0])
        for contrast,delta in r['comparisons'].items():
            aperture = contrast in ('current_to_old_opening','old_rgb_to_old_both')
            self.assertEqual(delta['visible_changed'],16 if aperture else 32)
            self.assertEqual((delta['answers_changed'],delta['lost']), (16,16) if aperture else (0,0))
