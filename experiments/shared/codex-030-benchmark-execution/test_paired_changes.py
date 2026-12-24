from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_compare as c


class Changes(unittest.TestCase):
    def test_same_policy_motion_sidecar_does_not_change_score(self):
        d = c.compare_runs(HERE/'smoke', HERE/'motion_smoke')
        self.assertEqual((d['common'],d['before_only'],d['after_only']),(2,0,0))
        self.assertIsNone(d['task_coverage'])
        self.assertEqual(d['by_probe']['s0']['strict']['both'],1)
        r = d['by_probe']['C2_rebind']
        self.assertEqual(r['retained_given_both_strict20']['neither'],1)
        self.assertEqual(r['terminal_goal_with_contact']['both'],1)
        self.assertEqual(r['probe_by_clean_before_after']['00']['11'],1)
        self.assertIsNone(r['lost_given_previous_success']['rate'])
        self.assertNotIn('strict',d['by_probe']['C3b_grasp_slip'])

    def test_real_same_id_different_handover_rejected(self):
        other = HERE.parent/'codex-029-user-benchmark/smoke'
        with self.assertRaisesRegex(ValueError,'Handover mismatch'):
            c.compare_runs(other,HERE/'smoke')

    def test_edited_card_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)/'fixture'
            shutil.copytree(HERE/'smoke',root)
            path = root/'card.json'
            card = json.loads(path.read_bytes())
            card['card_sha256'] = 'a'*64
            path.write_text(json.dumps(card),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'Card mismatch'):
                c.compare_runs(HERE/'smoke',root)

    def test_equal_hits_opposite_coverage(self):
        # 20 tasks x 5: one success each vs four tasks with 5/5. Both total 20/100.
        pairs = [(dict(strict=i==0,task=t),dict(strict=t<4,task=t)) for t in range(20) for i in range(5)]
        d = c.coverage(pairs)['tasks_with_at_least']
        self.assertEqual((d['1']['before_only'],d['5']['after_only']),(16,4))
        with self.assertRaises(ValueError):
            c.coverage(pairs[:-1])

    def test_same_marginal_gain_different_cost(self):
        bits = lambda key,a,b:(dict(group=key,strict=a),dict(group=key,strict=b))
        cells = c.crossed([bits('x',False,True),bits('y',False,True)],
                          {'x':bits('x',True,False),'y':bits('y',True,True)})
        self.assertEqual((cells['01']['10'],cells['01']['11']),(1,1))
        p = c.paired([(False,True),(True,False)])
        self.assertEqual((p['before_only'],p['after_only'],p['delta']),(1,1,0.))

    def test_recovery_common_support(self):
        yes = dict(confirmed=True,trigger=True,regrasp=True,relift=True,strict=True)
        no = dict(confirmed=False,trigger=True,regrasp=False,relift=False,strict=False)
        d = c.recovery([(yes,no),(no,yes)])
        self.assertEqual(d['before_strict_given_own_confirmed']['rate'],1.)
        self.assertIsNone(d['given_both_confirmed']['strict']['delta'])
        self.assertEqual(d['confirmed']['after_only'],1)
