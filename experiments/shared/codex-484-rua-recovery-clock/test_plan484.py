"""Offline extension and registry tests. No work is issued here."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import physical484 as runner
from physical484 import reg, base, read, digest
from test483 import tape


class TestExtension(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = reg.prior()
        cls.roster = read(reg.HERE/'plan.json')

    def test_registry(self):
        reg.verify(self.roster, self.prior)
        self.assertEqual(digest(self.roster), '1a498f10a53c97a9178d5f63799fb70a3ae0369749a8bf3aca8116123522efe5')
        self.assertEqual(len(set(base.keys(self.roster))), 385)
        self.assertEqual(sorted([*reg.SLOTS, *reg.old.DELAYS, 0, 8]), list(range(9)))

    def test_nonempty_exact_complement(self):
        for d in [0, 1, 4, 7, 8, 2., True, -1]:
            with self.assertRaises(ValueError):
                runner.synthesize(tape(False), tape(True), d)
        for d in (2,3,5,6):
            stop = 28*(146+d)
            raw, proof = runner.synthesize(tape(False), tape(True), d)
            self.assertEqual(raw, tape(False)[:stop]+tape(True)[stop:])
            self.assertEqual(proof['changed'], list(range(146+d,154)))

    def test_no_relabeling(self):
        for arm in [self.prior[0][0], self.prior[1], self.roster]:
            p = deepcopy(self.roster)
            job = p['jobs'][0]
            changed = arm['jobs'][1]['proof']['delivered']
            job['proof']['delivered'] = changed
            job['key'] = digest([job['start'], changed])
            with self.assertRaises(ValueError):
                reg.verify(p, self.prior)

    def test_incomplete_or_reordered(self):
        for mode in ('drop','swap','extra'):
            p = deepcopy(self.roster)
            jobs = p['jobs']
            if mode == 'drop':
                jobs.pop()
            elif mode == 'swap':
                jobs[0], jobs[4] = jobs[4], jobs[0]
            else:
                jobs.append(jobs[-1])
            with self.assertRaises(ValueError):
                reg.verify(p, self.prior)

    def test_slot_drift(self):
        for k, v in [('first', 147), ('lag', 2.0), ('changed', [148,149]), ('receipt_checked', 0)]:
            p = deepcopy(self.roster)
            p['jobs'][0]['proof'][k] = v
            with self.assertRaises(ValueError):
                reg.verify(p, self.prior)

    def test_conflict_in_another_root(self):
        with TemporaryDirectory() as folder:
            roots = [Path(folder).resolve()/s for s in ('a', 'b')]
            for root in roots:
                root.mkdir()
            keys = [digest(s) for s in ('fake issue','fake reset','fake replay')]
            runner.vacant(roots, keys)
            (roots[1]/keys[-1]).mkdir()
            with self.assertRaises(ValueError):
                runner.vacant(roots, keys)


if __name__ == '__main__':
    unittest.main()
