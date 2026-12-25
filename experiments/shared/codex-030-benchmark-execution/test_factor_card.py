"""Synthetic 26-block inputs only. These are not measurements of the running policies."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import acceptance
import factor_binding
import factor_binding_witness as witness
import factor_card
from test_factor_witness import artificial


class CalibrationCard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.stats = artificial()
        cls.panel = factor_binding.report(cls.doc)

    def test_independent_grid_and_fit_exclusion(self):
        doc = deepcopy(self.doc)
        for block in doc['rows']:
            for k, row in zip(factor_binding.fs.dev_keys(block['key'][0]), block['dev'], strict=True):
                if k[1] < 40:
                    row[0] = 'other'
            block['clean'] = [not v for v in block['clean']]
        with patch.object(factor_binding.fs, 'dev_keys', side_effect=AssertionError), \
                patch.object(factor_binding, 'by_source', side_effect=AssertionError):
            checked = witness.verify(doc, self.panel)
        self.assertEqual(checked, dict(blocks=26, validation_requests=3120, quartets_per_block=30,
                                       sources_per_block=3, arithmetic_only=True))

    def test_wrong_pairing_preserves_both_margins(self):
        # Swap layout partners for two starts within the same source. Even the source's
        # per-layout counts, pair classes and total number of quartets stay unchanged.
        doc = deepcopy(self.doc)
        block = doc['rows'][0]
        keyed = dict(zip(factor_binding.fs.dev_keys('A0'), block['dev'], strict=True))
        for i, first in ((40, 'AB'), (41, 'BA')):
            for layout in ('original', 'swapped'):
                for target, obj in zip('AB', first):
                    row = keyed[0,i,layout,target]
                    row[0], row[7] = obj, True
        right = factor_binding.report(doc)
        for letter in 'AB':
            a, b = (keyed[0, i, 'swapped', letter] for i in (40,41))
            a[:], b[:] = b[:], a[:]
        wrong = factor_binding.report(doc)
        for group in (lambda r:r['all'], lambda r:r['by_source']['0']):
            a, b = (group(panel['runs'][0]) for panel in (right, wrong))
            self.assertEqual(a['layouts'], b['layouts'])
            self.assertNotEqual(a['original_by_swapped'], b['original_by_swapped'])
        witness.verify(doc, wrong)
        with self.assertRaisesRegex(ValueError, 'binding cells'):
            witness.verify(doc, right)

    def test_reject_bad_header_run_and_source_table(self):
        for error in ('missing', 'reorder', 'run', 'training', 'interpretation', 'endpoint', 'source', 'extra'):
            doc, panel = deepcopy(self.doc), deepcopy(self.panel)
            block = panel['runs'][-1]
            if error == 'missing': panel['runs'].pop()
            if error == 'reorder': panel['runs'].reverse()
            if error == 'run': block['run'] = '0'*64
            if error == 'training': doc['rows'][-1]['weights'] = 'f'*64
            if error == 'interpretation': panel['attribution'] = 'identified'
            if error == 'endpoint': block['all']['outcomes']['four_joint']['k'] += 1
            if error == 'source': block['by_source']['2']['original_by_swapped']['AB']['BA'] += 1
            if error == 'extra': doc['rows'][-1]['unregistered_field'] = []
            with self.assertRaises(ValueError, msg=error):
                witness.verify(doc, panel)

    def test_cli_and_acceptance_do_not_suppress_fit_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'synthetic.json'
            path.write_bytes(json.dumps(self.doc).encode())
            args = ['--projection', str(path)]
            def run(script, data=None):
                return subprocess.check_output([sys.executable, str(HERE/script), *args], input=data)
            checked = json.loads(run('factor_binding_witness.py', run('factor_binding.py')))
            card = run('factor_card.py')
        result = acceptance.supplemental('07c', self.doc, None)
        self.assertEqual(result['binding_recount'], checked)
        self.assertEqual(result['card_sha256'], sha256(card).hexdigest())
        self.assertEqual(result['fit_failures'], [['A0D0',60702,450]])
        text = card.decode()
        self.assertEqual(text, factor_card.render(self.stats, self.panel))
        self.assertIn('3,120** validation requests, **324** training-start checks, **520** clean sentinels', text)
        self.assertIn('Causal attribution: `not_identified`', text)
        self.assertIn('A0D0/60702/450', text)
        self.assertIn('| A0D0 | 60702 | 450 | 8/12 FAIL |', text)
        self.assertIn('| fail | yes | not_identified |', text)
        self.assertIn('| pass | yes | positive |', text)
        self.assertEqual(sum(s.startswith(('| A0', '| A1D', '| A1 |')) for s in text.splitlines()), 26)
        self.assertEqual(text.count('| Interaction |'), 2)
