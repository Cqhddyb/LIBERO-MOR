from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factor_eval_spec as s
from dev_home import LIB


class RolloutPlan(unittest.TestCase):
    def test_full_denominators(self):
        self.assertEqual(len(set(s.run_keys())), 26)
        self.assertEqual(len(set(s.val_keys())), 120)
        for route,seed,n in s.run_keys():
            keys = s.dev_keys(route)
            self.assertEqual(set(k for k in keys if k[1] >= 40), set(s.val_keys()))
            self.assertEqual(len(keys), 138 if n == 0 else 132)
        self.assertEqual(sum(len(s.dev_keys(k)) for k,_,_ in s.run_keys()), 3444)
        self.assertEqual(Counter(s.instruction(k) for k in s.val_keys()), {s.prompt(i):40 for i in range(3)})

    def test_reject_out_of_scope_before_simulator(self):
        for bad in ((3,40,'swapped','A'), (0,40,'swapped','C'), (1,50,'original','A'),
                    (2,3,'original','A'), (0,20,'original','A'), (True,40,'swapped','B')):
            with self.assertRaises(ValueError):
                s.instruction(bad)
        self.assertEqual(len(s.clean_sentinel()), 20)
        self.assertEqual(s.asset_id(LIB), s.CLEAN_ASSET_ID)
