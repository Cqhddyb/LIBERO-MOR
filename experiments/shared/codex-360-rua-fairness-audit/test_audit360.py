"""Negative controls for the published camera-budget recount. No new trials."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_fairness_audit as audit


class TestFairnessAudit(unittest.TestCase):
    def setUp(self):
        self.live = json.loads(audit.raw(audit.LIVE/'card.json'))['transfer']
        self.paired = json.loads(audit.raw(audit.PAIRS/'transfer-card.json'))['paired']
        self.rows = self.live['rows']

    def test_unknown_scheduled_vs_observed(self):
        report = audit.deadline(self.live, self.paired)
        self.assertEqual(report['physical_net_count_bounds'], [0,2])
        self.assertEqual(report['same_work']['strict_each'], 4)
        self.assertEqual(report['same_work']['n'], 6)
        self.assertEqual(report['cache']['counts']['strict_called_failed'], 5)
        self.assertIsNone(report['cache']['remaining_at_motion_end']['reply_expired']['range_ns'])
        delta = report['same_work']['sum_cache_minus_repeat']
        self.assertEqual(delta['wall_ns'], delta['camera_ns']+delta['call_ns']+delta['other_ns'])

    def test_imputed_outcome_or_late_credit(self):
        for change in (lambda a: a['cost'].update(strict=False),lambda a: a.update(claims='FAILED')):
            rows = deepcopy(self.rows)
            change(next(r for r in rows if not r['motion_done']))
            with self.assertRaises(ValueError):
                audit.stages(rows)
        next(r for r in self.rows if r['end']=='terminal_reply_expired')['claims'] = 'DONE'
        with self.assertRaises(ValueError):
            audit.stages(self.rows)

    def test_wrong_terminal_clock(self):
        self.rows[0]['cost']['final']['control_ns'] += 1
        with self.assertRaises(ValueError):
            audit.stages(self.rows)

    def test_false_matching(self):
        for change in (dict(fault=True), dict(decision='RETRY'), dict(hits=1000),dict(returns=0)):
            data = deepcopy(self.live)
            data['rows'][0].update(change)
            with self.assertRaises(ValueError):
                audit.deadline(data, self.paired)

    def test_frozen_reference_and_nontext(self):
        audit.check_inputs()
        with self.assertRaises(ValueError):
            audit.bound(b'changed', audit.BINDING, 'test')
        with tempfile.TemporaryDirectory() as tmp:
            for ext in ('.json','.gz'):
                path = Path(tmp)/('example'+ext)
                path.write_bytes(b'{}\r\n')
                self.assertEqual(audit.raw(path), b'{}\n' if ext=='.json' else b'{}\r\n')


if __name__ == '__main__':
    unittest.main()
