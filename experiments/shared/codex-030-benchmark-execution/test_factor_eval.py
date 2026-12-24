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

    def test_receipts_abstentions_and_no_grasp(self):
        from factor_rollout_audit import metrics
        from dev_visibility import baseline
        refs = baseline()
        key = 0, 40, 'original', 'B'
        row = dict(key=list(key), handover=refs[0,40][0][1][0], cpu=True, first='none', first_t=None,
                   partner_terminal=False, actions='b'*64, terminal='c'*64, physics='d'*64,
                   state8='a'*64, horizon=235, motion=dict(targets=[dict(touch=None, attempts=[])]),
                   score=dict(strict=False, strict_first=None, goal_maintained=False, contact_steps={},
                              other_run3=False, followed=False, strict20=None, grasp_first=None))
        same = {}
        data = metrics(row, key, refs, same)
        self.assertEqual(data[:5], ['none', False, False, False, None])
        for patch in (dict(cpu=False), dict(state8='e'*64), dict(handover='f'*64), dict(first='B', first_t=23),
                      dict(score=dict(row['score'], strict20=False))):
            with self.assertRaises(ValueError):
                metrics(dict(row, **patch), key, refs, same)

    def test_evaluator_not_imported_into_policy(self):
        import subprocess, os
        p = Path(__file__).resolve().parent
        command = ('import factor_policy,sys; assert not set(sys.modules).intersection('
                   "{'dev_home','dev_collect','oracle','audit','factor_eval','auditable_verifier','libero'})")
        subprocess.run([sys.executable, '-c', command], cwd=p, check=True,
                       env=dict(os.environ, DIAG_ROUTE='A0', DIAG_SHA256='1'*64))

    def test_queue_is_paired_and_disjoint(self):
        from factor_dispatch import lanes
        schedules = lanes()
        self.assertEqual([len(k) for k in schedules], [9,9,8])
        self.assertEqual(sorted(sum(schedules, [])), sorted(s.run_keys()))
        for j, lane in enumerate(schedules):
            self.assertEqual({seed for a, seed, n in lane if n}, {s.SEEDS[j]})
