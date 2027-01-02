"""Exercise exclusion and evidence checks with synthetic refusals and the already published dev controls."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_isolated498 as r
from isolated498 import assess, completed, digest, panel, rejected, release, HERE, REJECT, SKIP


class Isolated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = panel.locked()
        cls.ticket = release(cls.p)
        cls.units = json.loads(gzip.decompress((HERE/'dev.json.gz').read_bytes()))['groups']

    def sample(self):
        return dict(release=digest(self.ticket), groups=[rejected(g) for g in self.p['groups'][2:]])

    def test_count(self):
        rep = assess(self.p, self.ticket, self.sample())
        self.assertEqual([rep['counts'][k] for k in (REJECT, SKIP)], [6,12])
        self.assertEqual(len(rep['ledger']), 18)
        self.assertIsNone(rep['policy_score'])
        self.assertFalse(rep['original_closed'])
        self.assertEqual(rep['ticks'], 0)

    def test_no_substitution(self):
        for j in range(4):
            doc = self.sample()
            items = doc['groups']
            if j == 0:
                items[0] = dict(index=2, units=self.units[0])
            elif j == 1:
                items.pop()
            elif j == 2:
                items[2] = items[1]
            else:
                items[1]['gate'] = 'different'
            with self.assertRaises(ValueError):
                assess(self.p, self.ticket, doc)

    def test_only_exact_failure(self):
        frames = [(HERE/'robot498.py',74,'execute'), (r.OLD/'control434.py',80,'__init__'),
                  (r.ROOT/'scripts/vla_diag_atlas_slide.py',25,'need')]
        pattern = [3,'four',None,ValueError(r.REASON),frames]
        self.assertTrue(r.initial_error(*pattern))
        for j, v in enumerate([2,'eight',{},ValueError('unknown'),frames[:-1]]):
            args = pattern.copy()
            args[j] = v
            self.assertFalse(r.initial_error(*args))

    def test_original_equivalence(self):
        report = panel.check(self.p,'dev')
        for i, units in enumerate(self.units):
            self.assertEqual(completed(self.p['groups'][i],units),report['groups'][i])

    def test_mismatched_data(self):
        for which in ('key','clock','image','replay','tape','signal','extra','expiry','missing'):
            u = deepcopy(self.units[0])
            m = u[1]['motion']
            if which == 'key':
                m['key'] = u[0]['motion']['key']
            elif which == 'clock':
                m['sim_us'] -= 1
            elif which == 'image':
                u[1]['screen']['pixels'][0] -= 1
            elif which == 'tape':
                m['commands'] = u[0]['motion']['commands']
            elif which == 'signal':
                m['signals'].pop()
            elif which == 'extra':
                m['other'] = 1
            elif which == 'expiry':
                u[1]['wall_ns'] = panel.task.WALL
            elif which == 'missing':
                u.pop()
            u[1]['replayed'] = digest(m) if which != 'replay' else '0'*64
            with self.subTest(which=which), self.assertRaises(ValueError):
                completed(self.p['groups'][0],u)

    def test_visibility(self):
        u = deepcopy(self.units[0])
        for unit in u:
            unit['screen']['pixels'][1] = 31
        self.assertEqual(completed(self.p['groups'][0],u)['excluded'], ['visibility'])

    def test_unissued(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as d:
            roots = [Path(d)/n for n in ('first','second')]
            for root in roots:
                root.mkdir()
            r.census(roots,'x',False)
            (roots[1]/'x').mkdir()
            for issued in (True,False):
                with self.assertRaises(ValueError):
                    r.census(roots,'x',issued)


if __name__ == '__main__':
    unittest.main()
