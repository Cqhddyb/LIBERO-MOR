import unittest

import numpy as np
import run155 as r


class Iterations(unittest.TestCase):
    def test_first_version(self):
        rows = r.read(r.HERE/'v1.json')
        self.assertEqual(r.sha(r.encode(rows)), '41eb96c2cbfaaafcbefc03edf59cb7956033bbdebf263166d464426a0a9f40c7')
        self.assertEqual([i for i, s in enumerate(r.verify(rows, 'v1')) if s['witness']], [0, 3, 6, 7])
        with self.assertRaises(ValueError):
            r.verify([rows[i] for i in (1, 2, 4, 5)], 'v2')

    def test_second_version(self):
        rows = r.read(r.HERE/'v2.json')
        self.assertEqual(r.sha(r.encode(rows)), 'de42e19829d6c78b3e660d94a311447f079a9b1e5cb3a5b715af72a389fefe1d')
        self.assertEqual([row['identity']['index'] for row, s in zip(rows, r.verify(rows, 'v2'))
                          if s['witness']], [4])

    def test_third_version(self):
        rows = r.read(r.HERE/'v3.json')
        self.assertEqual(r.sha(r.encode(rows)), '5a22be0b4356ffab1c440da2615f67879905e4e81c1cc5532af64525f8619e90')
        self.assertEqual([row['identity']['index'] for row, s in zip(rows, r.verify(rows, 'v3'))
                          if s['witness']], [5])

    def test_only_changed_controls(self):
        for version, (module, indices) in r.CASES.items():
            for i, row in enumerate(r.reference()):
                if i not in indices:
                    with self.assertRaises(ValueError):
                        r.identify(i, version)
                    continue
                s, _, op, _ = r.dev.roster()[i]
                start = np.array(row['marks']['tcp'])
                plan = list(module.targets(op, s.side, row, start))
                self.assertEqual(len(plan), 280)
                poses = np.array([p for p, _, _ in plan])
                self.assertTrue(np.allclose(poses[-10:], poses[-11]))
                for p, mat, grip in plan:
                    self.assertIn(grip, (-1, 0, 1))
                    self.assertAlmostEqual(np.linalg.det(mat), 1.)
                if version != 'v1':
                    old = list(r.motion.targets(op, s.side, row, start))
                    self.assertFalse(np.allclose(poses, [p for p, _, _ in old]))
