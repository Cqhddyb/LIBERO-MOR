"""Post-hoc paired-layout diagnostic: matching starts and target identity both matter."""
from copy import deepcopy
from itertools import product
import json
import subprocess
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import acceptance as a
import core_recount
import factor_binding
import factor_binding_witness as witness
from test_factor_witness import artificial
from vla_diag_binding import Quartet, TRANSITIONS, target_changes


class Layouts(unittest.TestCase):
    def test_every_cell_per_target(self):
        before, after = {}, {}
        for i, (orig, swap) in enumerate(product(TRANSITIONS, repeat=2)):
            for j, data in enumerate((before, after)):
                first = ('A','B') if orig[j] == '1' else ('none','other')
                first += ('A','B') if swap[j] == '1' else ('B','A')
                strict = (orig[j] == '0',)*2 + (swap[j] == '0',)*2
                data[i%2,i] = Quartet(first, strict, (i,))
        report = target_changes(before, after)
        self.assertEqual(report['all']['n'], 32)
        self.assertEqual([r['n'] for r in report['by_source'].values()], [16,16])
        for metric in ('first','strict'):
            stats = report['all'][metric]
            self.assertEqual(stats['original_by_swapped'], {k:dict.fromkeys(TRANSITIONS,2) for k in TRANSITIONS})
            self.assertEqual(stats['original_given_swap_gain']['10'], dict(k=2,n=8,rate=.25))

    def test_same_margins_different_targets_and_no_opportunity(self):
        def one(word):
            return {('source',3): Quartet(tuple(word),(False,)*4,('anchor',))}
        before = one('AABA')  # A only in original; nobody in swapped.
        same = target_changes(before, one('BAAA'))['all']
        other = target_changes(before, one('BABB'))['all']
        self.assertEqual(same['first']['original_given_swap_gain']['10']['k'], 1)
        self.assertEqual(other['first']['original_given_swap_gain']['10']['k'], 0)
        self.assertEqual(other['first']['original_given_swap_gain']['00']['k'], 1)
        self.assertEqual(other['strict']['original_given_swap_gain']['10'], dict(k=0,n=0,rate=None))
        with self.assertRaisesRegex(ValueError, 'Unmatched'):
            target_changes(before, {('source',3): Quartet(tuple('ABAB'), (True,)*4, ('another',))})

    def test_fit_union_excluded_and_seed_mismatch_rejected(self):
        doc, _ = artificial()
        checked = factor_binding.changes(doc)
        self.assertEqual(len(checked['comparisons']), 4)
        for result in checked['comparisons']:
            self.assertEqual(result['combined']['all']['n'], 180)
            self.assertEqual([x['all']['n'] for x in result['by_seed'].values()], [60]*3)
            self.assertEqual([x['n'] for x in result['combined']['by_source'].values()], [60]*3)
        changed = deepcopy(doc)
        for row in changed['rows']:
            for k, r in zip(factor_binding.fs.dev_keys(row['key'][0]), row['dev'], strict=True):
                if k[1] < 40:
                    r[0] = 'other'
        self.assertEqual(factor_binding.changes(changed), checked)
        panel = factor_binding.report(doc)
        for problem in ('seed','count','source','direction','rate'):
            bad = deepcopy(checked)
            item = bad['comparisons'][1]
            if problem == 'seed': item['by_seed']['60701'] = item['by_seed']['60702']
            if problem == 'count': item['combined']['all']['first']['original_by_swapped']['10']['01'] += 1
            if problem == 'source': item['combined']['by_source']['0']['n'] -= 1
            if problem == 'direction': bad['direction'] = 'D1-to-D0'
            if problem == 'rate': item['by_seed']['60703']['all']['strict']['original_given_swap_gain']['01']['rate'] = 9
            with self.assertRaises(ValueError, msg=problem):
                witness.verify_changes(doc, panel, bad)

    def test_public_core_margins_and_crosscheck(self):
        def pinned(tag):
            name, pin = a.PROJECTIONS[tag]
            return a.read_pin(HERE/name, pin)
        baseline, repeat = pinned('03'), pinned('05d')
        versions = pinned('09b')['policies']
        for pair, first, strict in [('repeat', (0,0,0,0,0), (0,0,0,0,0)),
                 ('zero-to-A0D0', (0,23,3,12,3), (0,18,0,3,0)),
                 ('zero-to-A0D1', (4,23,1,12,1), (0,18,0,3,0)),
                 ('A0D0-to-A0D1', (4,0,1,3,0), (0,0,0,0,0))]:
            if pair == 'repeat':
                before, after, args = baseline, repeat['base'], ['repeat']
            else:
                before, after = (versions[arm]['base'] for arm in pair.split('-to-'))
                args = ['changes', '--pair', pair]
            report = json.loads(subprocess.check_output([sys.executable, str(HERE/'motion_projection.py'),
                                                        *args, '--report', 'binding']))
            core_recount.check_binding(after, report, before)
            result = report['target_changes']
            self.assertEqual(result['all']['n'], 50)
            self.assertEqual([x['n'] for x in result['by_source'].values()], [10]*5)
            for metric, expected in [('first',first),('strict',strict)]:
                self.assertEqual(self.counts(result,metric), expected)
            result['all']['first']['original_by_swapped']['10']['01'] += 1
            with self.assertRaisesRegex(ValueError, 'target transition'):
                core_recount.check_binding(after, report, before)

    @staticmethod
    def counts(result, metric):
        m = result['all'][metric]['original_by_swapped']
        return (sum(m['01'].values()), sum(m['10'].values()), sum(r['01'] for r in m.values()),
                sum(r['10'] for r in m.values()), m['10']['01'])

    def test_public_development_margins_and_overlaps(self):
        name, pin = a.PROJECTIONS['07c']
        data = factor_binding.changes(a.read_pin(HERE/name, pin))
        self.assertIn('No gains', factor_binding.render_changes(data))
        expected = {('A0',450): ((5,47,12,6,5), (4,7,3,4,0)),
                    ('A0',1200): ((8,41,39,6,6), (0,8,17,1,0)),
                    ('A1',450): ((5,49,13,7,4), (1,8,0,1,0)),
                    ('A1',1200): ((9,39,41,4,1), (3,7,12,1,0))}
        for row in data['comparisons']:
            key = row['path'], row['step']
            self.assertEqual(tuple(self.counts(row['combined'], m) for m in ('first','strict')), expected.pop(key))
        self.assertFalse(expected)
