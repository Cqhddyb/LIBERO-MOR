"""Artificial exits and a tampered copy of a public receipt; no physics."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
import vla_diag_rua_load_window as window


def series(writers='sdd', h=5, role=0):
    obj = role//2
    row = [0]*12+[1 << obj, 3 << (2*obj), 7-(1 << obj), 7, 0, 0]
    row[4*obj+2] = 11000
    return [row[:] for _ in range(len(writers)*h)], [{'writer':'direct' if k == 'd' else 'skill'} for k in writers]


class Window(unittest.TestCase):
    def test_delay(self):
        for offset in (1, 3, 5, 10, 11):
            rows, blocks = series('sddd', role=2)
            rows[5+offset-1][13] = 4
            result = window.summary(window.events(rows, 2, blocks, 5))
            self.assertEqual(result['immediate'], offset == 1)
            self.assertEqual(result['delayed'], 1 < offset <= 10)
            self.assertEqual(result['still_loaded'], offset > 10)

    def test_table_and_regrasp(self):
        for field, value, name in ((14, 7, 'supported'), (2, 10000, 'near_table')):
            rows, blocks = series()
            rows[6][field] = value
            rows[9][13] = 0
            result = window.summary(window.events(rows, 0, blocks, 5))
            self.assertEqual(result[name], 1)
            self.assertEqual(result['high_loss_rate'], 0.)

    def test_censoring(self):
        for path, outcome in (('sd','end_of_budget'), ('sds','redelegated')):
            rows, blocks = series(path)
            rows[6][13] = 1
            result = window.summary(window.events(rows, 0, blocks, 5))
            self.assertEqual(result[outcome], 1)
            self.assertEqual(result['loss_seen_in_censored'], 1)
            self.assertIsNone(result['high_loss_rate'])

    def test_absent_load(self):
        rows, blocks = series()
        rows[4][13] = 0
        self.assertIsNone(window.summary(window.events(rows, 0, blocks, 5))['high_loss_rate'])
        self.assertEqual(window.events(rows, 0, series('ddd')[1], 5), [])

    def test_repeated(self):
        rows, blocks = series('sdsdd')
        events = window.events(rows, 0, blocks, 5)
        self.assertEqual([e['last_skill_tick'] for e in events], [5,15])
        self.assertEqual(window.summary(events)['observed'], 1)
        self.assertIsNone(window.summary(events[:1])['high_loss_rate'])

    def test_native_evidence(self):
        base = HERE.parent/window.EXAMPLES['441'][0]
        plan = window.read(base/'release.json')['plans']['open']
        ev = window.host.ref.ref.read(base/'open.json.gz')
        cat = window.host.catalog()
        pin = window.digest(plan)
        self.assertEqual(window.card(cat, plan, pin, ev, window.digest(ev))['all_events']['delayed'], 4)
        with self.assertRaises(ValueError):
            window.card(cat, plan, pin, ev, '0'*64)
        for part in ('grant', 'role', 'signal', 'missing'):
            copy = deepcopy(ev)
            u = copy['units'][0]
            if part == 'grant':
                u['trace']['grants'][0]['returned'] = False
            elif part == 'role':
                u['record']['binding']['role'] += 1
            elif part == 'signal':
                u['record']['signals'][150][13] ^= 1
            else:
                copy['units'].pop()
            with self.assertRaises(ValueError, msg=part):
                window.card(cat, plan, pin, copy, window.digest(copy))


if __name__ == '__main__':
    unittest.main()
