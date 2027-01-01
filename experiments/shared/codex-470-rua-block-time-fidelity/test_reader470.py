"""Negative controls for the public temporal fidelity report. No raw tapes required."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reader470 as r


class Receipt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = r.read(r.HERE/'plan.json')
        cls.data = json.loads(gzip.decompress((r.HERE/'treatments.json.gz').read_bytes()))

    def test_report(self):
        out = r.example()
        self.assertEqual(r.canonical(out), r.canonical(r.read(r.HERE/'summary.json')))
        self.assertEqual((out['starts'], out['native_sources'], out['physical_interventions']), (1,5,15))
        self.assertIsNone(out['participant_score'])
        for v in out['effects'].values():
            self.assertEqual(sum(v['patterns'].values()), 5)

    def test_missing_and_reused(self):
        u = self.data['units']
        for x in [u[:14], [u[1],*u[1:]], [u[1],u[0],*u[2:]]]:
            self.assertRaises(ValueError, r.compare, self.plan, dict(self.data, units=x))

    def test_different_receipt(self):
        for key in ('attested','replayed'):
            data = deepcopy(self.data)
            data['units'][1]['replay'][key] = 'f'*64
            self.assertRaises(ValueError, r.compare, self.plan, data)

    def test_resealed_command_drift(self):
        data = deepcopy(self.data)
        u = data['units'][0]
        u['blocks'][1]['axes'] = 'f'*64
        u['replay']['attested'] = r.digest([r.digest(u['motion']),u['blocks']])
        self.assertRaisesRegex(ValueError, 'chunk changed', r.compare, self.plan, data)

    def test_joint_only_changes_and_zero_tick(self):
        def row(bits):
            return {m:dict(target_grasp=0 if bit=='1' else None, other_grasp=None, first_hold=None,
                           nominal20=False, tolerant=False, strict=False, identical=False, first_signal_tick=1)
                    for m,bit in zip(r.MODES, bits)}
        summary, effects = r.tally([row('0001'),row('1110'),row('1100')])
        self.assertEqual(effects['target_grasp']['combined_only'], dict(gained=1,lost=1))
        self.assertEqual(effects['target_grasp']['change_from_native']['both'], dict(gained=1,lost=2))
        self.assertEqual(summary['native']['target_grasp'],2)


if __name__=='__main__':
    unittest.main()
