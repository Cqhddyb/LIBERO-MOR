"""Synthetic counterexamples only. No registered action or environment reset."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit367 as audit
from plan367 import ARMS, PHASES, VIEWS, group, pin, task


def synthetic(role=None, gap=100000):
    data = [[0]*14+[7, 0] for _ in range(280)]
    if role is not None:
        for i, r in enumerate(data):
            r[4*role] = (gap if role == 0 else -gap)*min(i+1, 100)//100
            if i < 100:
                r[12] = 1 << role
                r[13] = 3 << (2*role)
    return data


def fixture(i=0):
    start = dict(surface=True, contact=False, initial_zone=False, shift_um=5000, angle_mdeg=5000,
                 reset=pin([i]), end=pin(['end', i]), gap_um=100000, side_um=190000)
    view = dict(start=start, rgb={n:pin(n) for n in VIEWS}, pixels=[12, 12, 0], mask=pin('mask'))
    doc = dict(plan=pin('plan'), index=i, screens=[view, deepcopy(view)], arms=[])
    for j, key in enumerate(group(i)['keys']):
        m = dict(start=pin(start), key=key, states=pin('states'), raw=pin('contact'),
                 commands=audit.IDLE if j == 2 else pin(j), sim_us=14000000,
                 signals=synthetic(j if j < 2 else None))
        doc['arms'].append(dict(key=key, motion=m, wall_ns=1, replay_ns=1, replayed=pin(m)))
    return doc


class Align(unittest.TestCase):
    def test_no_language_direction_or_reset_shortcut(self):
        texts = {}
        for i in range(96):
            pair = [task.generate(i, j) for j in (0, 1)]
            self.assertEqual(pair[0][1].split('(:language')[0], pair[1][1].split('(:language')[0])
            for job, _ in pair:
                word = job['instruction']
                self.assertFalse(any(s in word for s in ('toward', 'away', 'centimeter', 'left', 'right')))
                self.assertEqual(job['seed'], 367000+i)
                texts.setdefault(tuple(job['semantic']), set()).add(word)
        self.assertEqual(len(texts), 12)
        self.assertTrue(all(len(v) == 1 for v in texts.values()))
        self.assertEqual(list(PHASES['pilot'])+list(PHASES['rest']), list(range(96)))
        for i, r in ((True, 0), (96, 0), (-1, 1), (0, 2), (1, True)):
            self.assertRaises(ValueError, task.generate, i, r)

    def test_target_identity_not_alignment_or_bilateral(self):
        for gap in (70000, -130000, 100000, -99999):
            for j in (0, 1):
                data = synthetic(j, gap)
                x, y = [task.score(data, gap, role) for role in (j, 1-j)]
                self.assertTrue(x['strict'] and x['low_impact'] and y['relation20'])
                self.assertFalse(x['nominal20'] or y['strict'] or y['low_impact'])
                self.assertTrue(y['other_first'])
                self.assertEqual((x['first_strict20'], x['bilateral_ticks']), (120, 100))

    def test_no_credit_for_nominal_or_passive(self):
        data = synthetic(0)
        for row in data:
            row[12:14] = [0, 0]
            row[15] = 1
        y = task.score(data, 100000, 0)
        self.assertTrue(y['nominal20'] and y['relation20'] and y['released20'])
        self.assertFalse(y['low_impact'])
        data[-21][12] = 1
        self.assertFalse(task.score(data, 100000, 0)['strict'])
        data[0][12] = 1
        self.assertTrue(task.score(data, 100000, 0)['strict'])

    def test_union_of_touches_and_end_clearance(self):
        data = synthetic(0)
        data[100][12] = data[101][12] = 6
        x = task.score(data, 100000, 0)
        self.assertTrue(x['low_impact'] and not x['strict'] and x['other_ticks'] == 2)
        data[102][12] = 4
        self.assertFalse(task.score(data, 100000, 0)['low_impact'])
        data[100][12] = data[101][12] = data[102][12] = 0
        data[-20][12] = 4
        self.assertFalse(task.score(data, 100000, 0)['low_impact'])

    def test_transient_damage_and_measured_anchor(self):
        for field, bad in ((2, -5001), (3, 10001), (5, -10001), (7, 10001), (8, 10001), (11, 10001)):
            rows = synthetic(0)
            rows[70][field] = bad
            self.assertFalse(task.score(rows, 100000, 0)['low_impact'])
        rows = synthetic(0)
        rows[130][8:10] = [10000, 1]
        self.assertFalse(task.score(rows, 100000, 0)['safe'])
        rows = synthetic(0)
        rows[-1][0], rows[-1][4] = 120001, 9999
        c = task.score(rows, 100000, 0)
        self.assertTrue(c['relation20'] and not c['strict'] and c['lost_at_end'])

    def test_recovered_and_lost(self):
        rows = synthetic(1)
        rows[-21][14] = 3
        x = task.score(rows, 100000, 1)
        self.assertTrue(x['ever_lost'] and not x['lost_at_end'] and x['strict'])
        rows[-20][5] = 20001
        x = task.score(rows, 100000, 1)
        self.assertTrue(x['ever_lost'] and x['lost_at_end'] and not x['low_impact'])

    def test_signals_reject_invalid(self):
        for f, v in ((3, -1), (12, True), (12, 8), (13, 63), (14, 8), (15, 4)):
            rows = synthetic(1)
            rows[0][f] = v
            self.assertRaises(ValueError, task.score, rows, 100000, 1)
        for data, gap, role in ((synthetic()[:-1], 90000, 0), (synthetic(), 69999, 1),
                                (synthetic(), 130001, 0), (synthetic(), 100000, True)):
            self.assertRaises(ValueError, task.score, data, gap, role)

    def test_selection_does_not_reuse_one_side(self):
        d = fixture()
        self.assertEqual(audit.recount_group(d, 0, d['plan'])['status'], 'paired')
        d['arms'][0]['motion']['signals'][60][2] = 8000
        d['arms'][0]['replayed'] = pin(d['arms'][0]['motion'])
        x, _ = audit.report([d], [0], d['plan'])
        self.assertEqual(x['qualified_requests'], 0)
        self.assertEqual(x['totals']['status'], {'one-sided':1})
        self.assertEqual(x['totals']['swapped']['relation20'], 2)

    def test_reject_incomplete_or_wrong_evidence(self):
        for change in (lambda d:d['arms'].pop(), lambda d:d['arms'].reverse(),
                       lambda d:d['arms'][2].update(wall_ns=task.WALL_NS),
                       lambda d:d['arms'][0]['motion'].update(raw=pin('wrong')),
                       lambda d:d['screens'][1]['rgb'].update(agentview=pin('mismatch')),
                       lambda d:d['screens'][1]['start'].update(reset=pin('mismatch')),
                       lambda d:d['screens'][0]['pixels'].pop()):
            d = fixture()
            change(d)
            self.assertRaises(ValueError, audit.recount_group, d, 0, d['plan'])
        self.assertRaises(ValueError, audit.report, [fixture()], PHASES['pilot'], pin('plan'))

    def test_screen_exclusion_is_visible(self):
        d = fixture()
        for view in d['screens']:
            view['pixels'][0] = 11
            view['start']['gap_um'] = -69999
        self.assertRaises(ValueError, audit.recount_group, d, 0, d['plan'])
        d['arms'].clear()
        x = audit.recount_group(d, 0, d['plan'])
        self.assertEqual(x['exclusions'], ['gap', 'visibility'])
        self.assertEqual(x['status'], 'rejected')

    def test_idle_cannot_be_another_push(self):
        d = fixture()
        idle = d['arms'][-1]
        idle['motion']['signals'] = synthetic(1)
        idle['replayed'] = pin(idle['motion'])
        self.assertRaises(ValueError, audit.recount_group, d, 0, d['plan'])


if __name__ == '__main__':
    unittest.main()
