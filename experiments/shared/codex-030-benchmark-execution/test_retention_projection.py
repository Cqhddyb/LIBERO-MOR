from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import retention_projection as r


def record(first, strict, followup):
    return dict(strict_first=first, strict=strict, strict20=followup)


class Retention(unittest.TestCase):
    def test_distinct_opportunities(self):
        held = record(15, True, True)
        lost = record(15, False, True)
        late = record(98, True, None)
        never = record(None, False, None)
        result = r.counts([(held, lost), (lost, held), (never, never), (held, late), (held, record(15, False, False))])
        self.assertEqual(result['strict']['control_only'], 2)
        self.assertEqual(result['ever_strict']['both'], 4)
        self.assertEqual(result['later_loss']['intervention_only'], 2)
        shared = result['retained_given_both_strict20']
        self.assertEqual((shared['n'], shared['intervention_only'], shared['control_only']), (2, 1, 1))
        empty = r.counts([(held, late)])['retained_given_both_strict20']
        self.assertIsNone(empty['control']['rate'])
        self.assertIsNone(empty['delta'])

    def test_missing_is_not_outside_design_or_nc(self):
        plan = {'a': {}, 'b': {}}
        for k in range(5):
            for probe in ('a', 'b') if k < 4 else ('a',):
                plan[probe][k] = dict(task_uid='t', suite='s', init_index=k, seed=k, max_steps=100,
                                      primary_targets=['t'], instruction='test', episode_id=probe+str(k))
        hit = ('a'*64, record(10, True, True))
        observations = {'a0': hit, 'b0': hit, 'a1': hit, 'b1': ('b'*64, hit[1]), 'a4': hit}
        result = r.contrast(plan, observations, 'a', 'b', nc={'b2'})
        self.assertEqual(result['coverage'], dict(planned=4, matched=1, outside_control=1,
                                                 missing=1, unmatched_handover=1, nc=1))
        self.assertEqual(result['events']['strict']['n'], 1)
        plan['b'][2]['seed'] = 7
        with self.assertRaisesRegex(ValueError, 'mismatched request'):
            r.contrast(plan, observations, 'a', 'b')

    def test_isolated_standard_library(self):
        cmd = [sys.executable, '-I', '-S', str(HERE/'retention_projection.py')]
        report = json.loads(subprocess.check_output(cmd))
        text = subprocess.check_output(cmd+['--markdown'], text=True)
        self.assertEqual(text, r.markdown(report)+'\n')
        for name, data in report['contrasts'].items():
            self.assertEqual(data['coverage'], dict(planned=40, matched=40, outside_control=0 if name=='C4a' else 60,
                                                    missing=0, unmatched_handover=0, nc=0))
            eligible = data['events']['retained_given_both_strict20']['n']
            self.assertEqual(eligible, {'C4a':11, 'C4b':0, 'C4c':17}[name])
            self.assertEqual(len(data['by_source']), 8)
        self.assertIn('No opportunity', text)

    def test_tamper_with_compact_input(self):
        original = json.loads((HERE/'external_core.json').read_bytes())
        for change in ('missing', 'duplicate', 'start'):
            doc = deepcopy(original)
            if change == 'missing':
                doc['rows'].pop()
            elif change == 'duplicate':
                doc['rows'][0] = doc['rows'][1]
            else:
                doc['handover_by_index'][0] = 'f'*64
            with self.subTest(change=change), self.assertRaises(ValueError):
                r.project(doc)

    def test_production_by_source_even_when_totals_match(self):
        import external_projection as external
        from vla_diag_sensors import sensor_report
        doc = json.loads((HERE/'external_core.json').read_bytes())
        card, _, rows = external.unpack(doc)
        sensors = sensor_report(card, rows)
        self.assertEqual(r.check(doc, sensors), '813c268c9fea767cd1610531f56c98fc3cbc95e92c6f0fbccfdc955176c420f1')
        group = next(iter(sensors['contrasts']['C4b']['by_task'].values()))
        group['retained_given_both_strict20']['before']['rate'] = 0
        with self.assertRaisesRegex(ValueError, 'retained_given_both_strict20'):
            r.check(doc, sensors)
