"""Verify control allocation and log integrity without training or weights."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factor_spec as s
import factor_model as m


class TrainingTest(unittest.TestCase):

    def test_controls_and_training_log(self):
        from factor_train import control_ids
        from factor_audit import validate
        controls = []
        for condition in ('D0','D1'):
            keys = s.assignments(condition)
            controls.extend(keys[j] for j,t in control_ids(keys))
        self.assertEqual((len(controls), len(set(controls))), (24, 18))
        seed = s.SEEDS[1]
        log = dict(schema='dev-factor-training-v1', seed=seed, arm='A1D0', corpus='a'*64,
                   backbone=m.BACKBONE['model.safetensors'], parameter_counts=[450046176,402737376],
                   validation_evaluated=False, initial_fit=[1.]*12,
                   history=[[n, .2, .5, s.learning_rate(n)] for n in range(1,451)],
                   snapshots=[dict(step=450, fit=[.1]*12, exposures=7200, weights='b'*64,
                                   noise='c'*64, schedule=s.schedule_digest(seed,450))])
        self.assertEqual(validate(log, 'A1D0', seed, 'a'*64, 450)['initial_fit'], 1.)
        for patch in (dict(arm='A1D1'), dict(history=log['history'][:-1]), dict(initial_fit=[float('nan')]*12),
                      dict(snapshots=[dict(log['snapshots'][0], exposures=7199)])):
            with self.assertRaises(ValueError):
                validate(dict(log, **patch), 'A1D0', seed, 'a'*64, 450)
