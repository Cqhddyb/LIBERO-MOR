"""Recompute both completed split-device development ledgers, not a new physics replay."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[2]/'scripts/vla_diag_route.py'


class MatchedRouting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = [HERE/f'route_{s}.json' for s in ('2b','8b')]
        cls.pins = [hashlib.sha256(p.read_bytes()).hexdigest() for p in files]
        cls.raw = subprocess.check_output([sys.executable,str(SCRIPT),str(files[0]),'--compare',str(files[1])])
        cls.out = json.loads(cls.raw)
        cls.pair = [cls.out[k] for k in ('left','right')]

    def test_pinned_ledger_and_full_remote_recomputation(self):
        self.assertEqual(self.pins,['01c8fc2f0b79565724b50c65763d04d8b8f120c208d70239ded1a65fd5e72d09',
                                    'e3ed1762ed3efa300fa10c0050f5db5946e4f4c064e192718ce9a4ad3e1d2fe3'])
        self.assertEqual(hashlib.sha256(self.raw.replace(b'\r\n',b'\n')).hexdigest(),
                         'b38b805c1db66b94cc26dfdcfe3d61a20e73ccc6d0cdacb46289f77c5ebc7b94')
        for c in self.pair:
            self.assertEqual((c['physical_branches'],c['control_calls'],c['shadow_calls'],
                              c['rejected_calls'],c['formal_n']),(24,12,132,0,0))
            self.assertFalse(any(c['development_signal'].values()))

    def test_rule_reversal_is_not_state_response(self):
        for c,flips,both in zip(self.pair,[0,8],[0,3]):
            q = c['paired_queries']
            r = q['reverse_grip_rule']
            self.assertEqual((r['eligible'],r['changed']['k'],r['both_correct']['k']),(8,flips,both))
            r = q['grip_truth_changed']
            self.assertEqual((r['candidates'],r['eligible'],r['changed']['k']),(8,6,0))
            literal = c['full_grid_lookup_including_primary']['literal']
            self.assertEqual((literal['direct']['correct'],literal['direct']['strict'],literal['n']),(24,17,24))
        self.assertEqual(self.out['right_vs_left']['grip'],dict(n=8,changed_skill=4,corrected=2,regressed=2,
                                                                strict_gain=1,strict_loss=2))

    def test_opposite_branch_success_or_shared_failure(self):
        for c,spatial,grip in zip(self.pair,[(3,3),(3,4)],[(2,5),(3,5)]):
            for name,counts,shared in [('spatial',spatial,1),('grip',grip,3)]:
                online = c['online'][name]
                rescues = online['switch_rescues_wrong']
                self.assertEqual((rescues['k'],rescues['n']),counts)
                self.assertEqual(online['both_fail'],shared)
