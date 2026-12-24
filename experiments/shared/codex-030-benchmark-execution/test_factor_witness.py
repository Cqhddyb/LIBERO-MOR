"""In-memory statistical controls only. These are not rollout data or policy scores."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import random
import sys
import unittest
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import factor_statistics as fs
import factor_witness as witness


def artificial():
    """Non-constant paired outcomes; one fit fails at the lower budget only."""
    rng = random.Random(4561)
    training = json.loads((HERE/'factor_training.json').read_bytes())
    weights = fs.bindings(training)
    rows = []
    for key in fs.run_keys():
        arm, seed, step = key
        dev = []
        seen = 0
        for source, i, layout, letter in fs.dev_keys(arm):
            if i < 40:
                seen += 1
                correct = seen <= (8 if key == ('A0D0', 60702, 450) else 9)
            else:
                p = {'A0':.12,'A1':.31,'A0D0':.09,'A0D1':.73,'A1D0':.26,'A1D1':.81}[arm]
                correct = rng.random() < (p if layout == 'swapped' else .4 + .12 * source)
            label = letter if correct else rng.choice(['other', 'none', 'B' if letter == 'A' else 'A'])
            grasp = correct or (label != 'none' and rng.random() < .2)
            strict = grasp and rng.random() < .54
            lost = not strict and grasp and rng.random() < .35
            followed = (strict or lost) and rng.random() < .9
            dev.append([label, strict, rng.random()<.4, followed, rng.random()<.7 if followed else None,
                        lost, not strict and rng.random()<.12, grasp, grasp, strict, strict, False, False])
        rows.append(dict(key=list(key), run=hashlib.sha256(('test-only:'+repr(key)).encode()).hexdigest(),
                         weights=weights[key], dev=dev, clean=[rng.random()<.6 for _ in range(20)]))
    projection = dict(schema='dev-factor-projection-v1', fields=list(fs.DEV_FIELDS), training_sha256=fs.FIT_PIN, rows=rows)
    return projection, fs.report(projection, training, fs.FIT_PIN)


class FactorWitness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.projection, cls.report = artificial()

    def test_all_estimates_against_direct_indexing(self):
        with patch.object(fs, 'effects', side_effect=AssertionError('Do not reuse production statistics')):
            audit = witness.verify(self.projection, self.report)
        self.assertEqual(audit['estimates_and_intervals'], 238)
        self.assertEqual(audit['gates'], 7)
        self.assertEqual(audit['fit_failures'], 1)
        self.assertEqual(self.report['fit_failures'], [['A0D0',60702,450]])
        primary = self.report['effects']['swapped_requested']['contrasts']
        self.assertEqual(primary['coverage_given_A0']['gate']['response'], 'not_identified')
        self.assertTrue(primary['coverage_given_A0']['gate']['same_nonzero_direction'])
        self.assertEqual(primary['coverage_given_A1']['gate']['response'], 'positive')

    def test_missing_rows_denominator_rollout_and_fit_union(self):
        for error in ('require 26', 'denominators', 'fit union', 'block counts', 'run binding', 'fit failures'):
            d, r = deepcopy(self.projection), deepcopy(self.report)
            if error == 'require 26': d['rows'].pop()
            if error == 'denominators': r['n']['fit'] += 12
            if error == 'fit union': d['rows'][0]['dev'].pop()
            if error == 'block counts': r['runs'][0]['validation']['swapped']['per_pair'][2]['first']['none'] += 1
            if error == 'run binding': d['rows'][1]['run'] = d['rows'][0]['run']
            if error == 'fit failures': r['fit_failures'] = []
            with self.assertRaisesRegex(ValueError, error):
                witness.recount(d, r)

    def test_edited_interval_and_false_gate_rejected(self):
        altered = deepcopy(self.report)
        altered['effects']['clean_strict']['zero_A1_minus_A0']['ci95'][0] += .001
        with self.assertRaisesRegex(ValueError, 'ci95'):
            witness.verify(self.projection, altered)
        altered = deepcopy(self.report)
        item = altered['effects']['swapped_requested']['contrasts']['coverage_given_A0']
        item['gate'].update(fit_ok=True, response='positive')
        with self.assertRaisesRegex(ValueError, 'response gate'):
            witness.verify(self.projection, altered)

    def test_sign_is_not_a_rounded_threshold(self):
        low = dict(delta=-.1)
        high = dict(delta=-.2, seed=[-.1,-.2,-.3], ci95=[-.25,-1e-14])
        response = lambda: witness.decision('interaction', low, high, [])['response']
        self.assertEqual(response(), 'negative')
        high['ci95'][1] = 0.
        self.assertEqual(response(), 'not_identified')
        high['ci95'][1] = -.02
        high['seed'][2] = .1
        self.assertEqual(response(), 'not_identified')

    def test_fixed_draws_and_known_quantiles(self):
        dev, clean = witness.indices()
        self.assertTrue(np.array_equal(dev.reshape(-1,3,30)[:,:,0]//30, clean.reshape(-1,3,20)[:,:,0]//20))
        # An exact contrast counts even if one arm has no successful outcomes.
        point = witness.estimate(np.full((3,3,10),-.25), dev)
        self.assertEqual(point['ci95'], [-.25,-.25])
        self.assertEqual(point['leave_one_out_range'], [-.25,-.25])
        self.assertEqual(witness.factorial(1,0,0,1)['interaction'], 2)
