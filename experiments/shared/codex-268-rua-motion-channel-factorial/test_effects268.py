"""Exhaust all 16 patterns, check ties with exchanges, reject partial observations."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_motion_factorial as report
sys.path.insert(0,str(Path(__file__).resolve().parent))
import independent268 as independent
import card268 as main


def row(bits):
    return dict(zip(report.ARMS,[x=='1' for x in bits],strict=True))


class Factorial(unittest.TestCase):
    def test_exhaustive(self):
        groups = {'unchanged':'0000','xyz_only':'0101','rot_only':'0011','either_alone':'0111',
                  'joint_only':'0001','cancel_xyz':'0100','cancel_rot':'0010','cancel_both':'0110'}
        for key,s in groups.items():
            flags = list(row(s).values())
            self.assertEqual(report.pattern(flags),key)
            self.assertEqual(report.pattern([not v for v in flags]),key)
        p = report.panel({s:row(s) for s in report.SIGNATURES})
        self.assertEqual(set(p['patterns'].values()),{2})
        self.assertEqual(list(p['interaction_counts'].values()),[1,4,6,4,1])
        self.assertEqual(set(p['ones'].values()),{8})
        self.assertEqual(p['interaction_sum'],0)

    def test_tied_exchange(self):
        p = report.panel({'a':row('1110'),'b':row('0001'),'c':row('1011')})
        self.assertEqual(p['ones']['both'],p['ones']['original'])
        self.assertEqual(p['changes']['both'],{'loss':1,'gain':1})
        self.assertEqual(p['patterns']['joint_only'],2)
        self.assertEqual(p['patterns']['cancel_xyz'],1)
        self.assertEqual(p['interaction_sum'],1)

    def test_synthetic_reader_parity(self):
        # Permuted old logs are a counter test, NOT matched physical interventions.
        data = main.old.accepted(main.OLD,main.audit.card.SHARDS)
        groups = {str(i):dict(original=data[i]['f32'],xyz=data[i+1]['q127'],
                              rot=data[i+1]['q7'],both=data[i]['q7']) for i in range(0,126,2)}
        self.assertEqual(main.panel(groups),independent.describe([tuple(g.values()) for g in groups.values()]))
        groups.pop('0')
        with self.assertRaises(ValueError):
            main.panel(groups)

    def test_incomplete(self):
        for bad in [{},{'a':{}},{'a':dict(row('1110'),both=None)},{'a':dict(row('1110'),xyz=1)},
                    {'a':dict(row('1110'),extra=True)},{'':row('1111')}]:
            with self.assertRaises(ValueError):
                report.panel(bad)


if __name__=='__main__':
    unittest.main()
