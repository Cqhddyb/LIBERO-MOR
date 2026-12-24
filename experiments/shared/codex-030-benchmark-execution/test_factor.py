"""Offline tests for exposure, causal mask scope and scheduling. No weights accessed."""
from collections import Counter
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factor_spec as s
import factor_model as m


class Flags(np.ndarray):
    def clone(self):
        return self.copy()


class FactorTest(unittest.TestCase):
    def test_only_vision_queries_lose_access_to_language_keys(self):
        flags = np.zeros((2, 16+48+1), dtype=bool).view(Flags)
        flags[:, -1] = True
        opts = [m.route_flags(flags, 48, a) for a in ('A0', 'A1')]
        np.testing.assert_array_equal(opts[0], flags)
        def mask(x):
            idx = np.cumsum(np.concatenate((x,np.ones((2,50))), axis=1), axis=1)
            return idx[:,None,:] <= idx[:,:,None]
        ref = mask(flags)
        ref[:,:16,16:64] = False
        np.testing.assert_array_equal(mask(opts[1]), ref)
        with self.assertRaises(ValueError):
            m.route_flags(flags, 46, 'A1')

    def test_equal_time_and_instruction_budgets(self):
        all_hashes = set()
        d0, d1 = (s.assignments(d) for d in ('D0','D1'))
        self.assertEqual(list(map(s.request,d0)), list(map(s.request,d1)))
        for seed in s.SEEDS:
            steps = list(s.batch_schedule(seed))
            self.assertEqual(len(steps), s.BUDGETS[-1]*s.ACCUM)
            for batch in steps:
                self.assertEqual(len(batch), s.MICRO)
                for j in (0,4):
                    block = batch[j:j+4]
                    self.assertEqual(len({d1[i][0] for i, t in block}), 1)
                    self.assertEqual(len({t for i, t in block}), 1)
                    self.assertEqual([(d1[i][2], d1[i][3]) for i,t in block],
                                     [('original','A'),('original','B'),('swapped','A'),('swapped','B')])
            for n in s.BUDGETS:
                items = [r for batch in steps[:n*s.ACCUM] for r in batch]
                self.assertEqual(len(set(items)), n*16)
                self.assertEqual(Counter(i for i, t in items), {j:n*16//120 for j in range(120)})
                all_hashes.add(s.schedule_digest(seed, n))
        self.assertEqual(len(all_hashes), len(s.SEEDS)*len(s.BUDGETS))

    def test_chunk_boundaries_and_lr(self):
        self.assertEqual([s.padding(i) for i in (0, 185, 186, 234)], [0,0,1,49])
        with self.assertRaises(ValueError):
            s.padding(235)
        for i in (-1, 3, 7, False):
            with self.assertRaises(ValueError):
                s.prompt(i)
        self.assertAlmostEqual(s.learning_rate(120), 1e-5)
        self.assertAlmostEqual(s.learning_rate(1200), 1e-6)
        self.assertGreater(s.learning_rate(450), s.learning_rate(1200))
