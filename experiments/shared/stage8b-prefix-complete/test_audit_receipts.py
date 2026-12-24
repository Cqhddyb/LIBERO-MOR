"""Synthetic 02c tests: no rollout, no missing-value imputation and no Stage 9 decision."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_receipts as audit


def fake_receipts():
    pins = json.loads((audit.HERE / 'inputs_2026-12-24.json').read_bytes())['pools']
    history = []
    for s in [1, *range(100, 2001, 100)]:
        lr = 1.5e-5*s/200 if s <= 200 else 1.5e-6 + 6.75e-6*(1+math.cos(math.pi*(s-201)/1800))
        history.append(dict(step=s, loss=1, lr=round(lr, 8), grad_norm=1))
    train, arms = {}, {}
    for i, (arm, (clean, swap, drop)) in enumerate(audit.ARMS.items()):
        mid, final = f'{2*i:064x}', f'{2*i+1:064x}'
        mix = {'P_onmanifold_swap_e1': swap, 'P_onmanifold_drop_recov': drop}
        train[arm] = dict(schema='stage8-onmanifold-train-summary-v1', backbone='lerobot/smolvla_libero',
                          arm=arm.replace('prefix_', 'onmanifold_'), action_source='policy_closed_loop_onmanifold',
                          base_weights_sha256=audit.BASE, mid_weights_sha256=mid, final_weights_sha256=final,
                          trainable_params=402737376, clean_replay_frames=254877, clean_replay_tasks=37,
                          dev_anchor_frames=4995, dev_prefix_frames=37, dev_anchor_micro_batch=1,
                          clean_micro_batch=clean, global_batch_size=64, seed=60500, peak_lr=1.5e-5,
                          min_lr=1.5e-6, warmup_steps=200, sample_exposures_total=128000, steps=2000,
                          sample_exposures_repair=8000*(swap+drop), repair_micro_batch_total=swap+drop,
                          repair_mix_fraction=(swap+drop)/16, sealed_holdout_excluded=True,
                          sealed_prompt_strings_present=False, expert_only=False, history=history, final_loss=1,
                          repair_pools={p: dict(pins[p], micro_batch=n, mix_fraction=n/16, sample_exposures=n*8000)
                                        for p, n in mix.items() if n})
        arms[arm] = dict(formal_gate=None, reason='verbatim_prompt_overlap', mid_sha256=mid, final_sha256=final,
                         clean_n=185, clean_success=185, e0_original_a_n=40, e0_original_a_strict=40, final_loss=1,
                         clean_per_task=dict(libero_spatial=[5]*10, libero_object=[5]*7, libero_goal=[5]*10, libero_10=[5]*10),
                         probes={p: dict(observed=o, frozen=n, withheld=n-o, strict=o, relaxed=o, regrasp=o,
                                         other_run3=0, first_grasp_correct=o, followed=0, strict20=0)
                                 for p, (o, n) in audit.COVERAGE.items()})
    return train, dict(schema='stage8b-incomplete-v1', formal_complete=False, arms=arms)


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.train, self.replay = fake_receipts()
        self.arm = 'prefix_drop_6p25'

    def test_perfect_observations_stay_partial(self):
        report = audit.rebuild(self.train, self.replay)
        self.assertIs(report['formal_complete'], False)
        self.assertIsNone(report['formal_gate'])
        for r in report['arms'].values():
            self.assertIsNone(r['formal_gate'])
            self.assertEqual(r['probes']['E0']['strict']['count_bounds'], [140, 160])
            self.assertEqual(r['probes']['E4-static']['other_run3']['count_bounds'], [0, 6])
            self.assertEqual(r['probes']['E1']['followed'], 0)
        c = report['arms'][self.arm]['clean']
        self.assertEqual(c['delta_hits'], 185-119)
        self.assertEqual([x['previous'] for x in c['by_source'].values()], [0, 8, 111])
        self.assertEqual(sum(x['delta_hits'] for x in c['by_source'].values()), c['delta_hits'])

    def test_boundary_146_is_an_integer_not_a_rounded_rate(self):
        r = self.replay['arms'][self.arm]
        r['clean_per_task']['libero_spatial'] = [1]*10
        r['clean_success'] = 145
        for i, shortage in enumerate([1, 0]):
            r['clean_success'] += i
            r['clean_per_task']['libero_spatial'][0] += i
            c = audit.rebuild(self.train, self.replay)['arms'][self.arm]['clean']
            self.assertEqual(c['clean_shortfall'], shortage)

    def test_reject_training_drift(self):
        for diff in (dict(seed=0), dict(dev_anchor_frames=20692), dict(steps=1000), dict(history=[]),
                     dict(sample_exposures_repair=16000), dict(sealed_holdout_excluded=False),
                     dict(final_weights_sha256=self.train[self.arm]['mid_weights_sha256'])):
            train = copy.deepcopy(self.train)
            train[self.arm].update(diff)
            with self.assertRaises(ValueError):
                audit.check_training(train)

    def test_reject_changed_scope_and_missing_binding(self):
        for field, value in [('clean_n', 184), ('e0_original_a_n', 39), ('final_sha256', 'changed'),
                             ('formal_gate', False), ('clean_success', 170)]:
            bad = copy.deepcopy(self.replay)
            bad['arms'][self.arm][field] = value
            with self.assertRaises(ValueError):
                audit.rebuild(self.train, bad)
        for field, value in [('observed', 41), ('frozen', 42), ('strict20', 1), ('strict', True), ('relaxed', 40)]:
            bad = copy.deepcopy(self.replay)
            bad['arms'][self.arm]['probes']['E1'][field] = value
            with self.assertRaises(ValueError):
                audit.rebuild(self.train, bad)

    def test_reject_missing_and_unexpected_arms(self):
        for name in ('missing', 'extra'):
            bad = copy.deepcopy(self.replay)
            if name == 'missing':
                del bad['arms'][self.arm]
            else:
                bad['arms']['best'] = bad['arms'][self.arm]
            with self.assertRaises(ValueError):
                audit.rebuild(self.train, bad)
