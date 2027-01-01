"""Offline synthetic panel tests; no qualification or simulator read."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-438-atlas-lift-return')]
from bundle440 import kit, package, pin, bytes_of
from test438 import quiet, lift


def touch(role):
    rows = [quiet() for _ in range(280)]
    for start in (25, 65)[:1+role%2]:
        for r in rows[start:start+3]:
            r[12] = 1 << (role//2)
            r[13] = 1 << (2*(role//2))
    return rows


def fixture():
    cat = dict(version=kit.VERSION, qualifications={k:pin([k]) for k in kit.PANELS},
               groups=[kit.entry(k, 0, pin(k)) for k in kit.PANELS])
    entries = []
    for g, positive in zip(cat['groups'], (touch, lift), strict=True):
        q = cat['qualifications'][g['panel']]
        actor = pin(['qualification', q])
        rows = [dict(binding=kit.binding(g, j), actor=actor, signals=positive(j), sim_us=14000000) for j in range(4)]
        entries.append(dict(qualification=q, active=dict(catalog=pin(cat), group=g['id'], actor=actor, rows=rows),
                            stationary=dict(binding=kit.binding(g, 0), sim_us=14000000, signals=[quiet() for _ in range(280)])))
    return cat, entries


class TestQuartets(unittest.TestCase):
    def test_no_action(self):
        cat, entries = fixture()
        for g, doc in zip(cat['groups'], entries, strict=True):
            x = kit.example(cat, g, doc)
            self.assertEqual(x['achieved'], [0, 1, 2, 3])
            self.assertTrue(x['idle_nominal20'] and not x['idle_strict_any'])
            self.assertEqual(x['idle_executions'], 1)

    def test_swapped_trace_is_wrong_not_new_trial(self):
        cat, entries = fixture()
        for g, doc in zip(cat['groups'], entries, strict=True):
            batch = doc['active']
            x, y = batch['rows'][:2]
            x['signals'], y['signals'] = y['signals'], x['signals']
            out = kit.score(cat, g, batch['actor'], batch)
            self.assertEqual((out['strict'], out['denominator']), (2, 4))
            self.assertEqual([z['completed'] for z in out['rows']], [1, 0, 2, 3])
            self.assertFalse(out['physical_replay_verified'] or out['certified'])

    def test_bad_bindings(self):
        cat, entries = fixture()
        g = cat['groups'][0]
        for field in ('short', 'order', 'seed', 'screen', 'actor', 'catalog', 'sim', 'clock', 'signal'):
            batch = deepcopy(entries[0]['active'])
            rows = batch['rows']
            if field == 'short':
                rows.pop()
            elif field == 'order':
                rows.reverse()
            elif field == 'seed':
                rows[0]['binding']['seed'] += 1
            elif field == 'screen':
                rows[0]['binding']['screen'] = pin('another')
            elif field == 'actor':
                rows[0]['actor'] = pin('different')
            elif field == 'catalog':
                batch['catalog'] = pin('other')
            elif field == 'clock':
                rows[0]['sim_us'] = 14000000.0
            elif field == 'sim':
                rows[0]['sim_us'] -= 1
            else:
                rows[0]['signals'].pop()
            with self.assertRaises(ValueError, msg=field):
                kit.score(cat, g, batch['actor'], batch)

    def test_catalog(self):
        cat, _ = fixture()
        for key in ('index', 'clearance', 'id', 'screen'):
            copy = deepcopy(cat)
            copy['groups'][0][key] = copy['groups'][1][key] if key != 'index' else 1
            with self.assertRaises(ValueError):
                kit.validate(copy)

    def test_output(self):
        cat, _ = fixture()
        with TemporaryDirectory() as d:
            where = Path(d)/'example'
            kit.export(cat['groups'][0], where)
            self.assertEqual(len(list(where.glob('*.bddl'))), 4)
            with self.assertRaises(FileExistsError):
                kit.export(cat['groups'][1], where)
            f = Path(d)/'data'
            f.write_bytes(bytes_of(cat))
            self.assertEqual(kit.read(f, pin(cat)), cat)
            with self.assertRaises(ValueError):
                kit.read(f, pin(1))
            f.write_bytes(b'{"key":0,"key":0}')
            with self.assertRaises(ValueError):
                kit.read(f, pin(dict(key=0)))

    def test_reproducible(self):
        self.assertEqual(package({'a':b'a', 'b':b'b'}), package({'b':b'b', 'a':b'a'}))
        with self.assertRaises(ValueError):
            package({'../bad':b'no'})


if __name__ == '__main__':
    unittest.main()
