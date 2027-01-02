from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import wire493 as w


def check(a,b):
    return w.api.diagnose(a,b,first=0,stop=2,width=2)


class Wire(unittest.TestCase):
    def test_constant_is_ambiguous(self):
        report = check(bytes(56),bytes(56))
        self.assertTrue(report['bit_exact'])
        self.assertEqual(report['identification'],'ambiguous')
        self.assertEqual(len(report['consistent_with']),4)

    def test_signed_zero_is_not_transparent(self):
        report = check(bytes(56),bytes(55)+bytes([128]))
        self.assertEqual(report['consistent_with'],[])
        self.assertEqual(report['first_difference'],[1,6])
        self.assertEqual(report['off_target_changes'],1)

    def test_cancelled_sum(self):
        a = struct.pack('<14f',.25,.25,0,0,0,0,0,-.25,-.25,0,0,0,0,0)
        part = check(a,bytes(56))['axes']['y']
        self.assertEqual(part['max_whole_sum'],0.)
        self.assertEqual(part['max_partial_sum'],.25)
        self.assertEqual(part['erased'],2)

    def test_refuse_truncation_and_bad_receiver(self):
        for b in [bytes(28),struct.pack('<f',float('nan'))+bytes(52)]:
            with self.assertRaises(ValueError):
                check(bytes(56),b)

    def test_panel(self):
        m = w.example()['modes']
        self.assertEqual(sum(a['erased'] for a in m['q255']['axes'].values()),648)
        self.assertEqual(sum(a['reversed'] for a in m['mean']['axes'].values()),454)
        self.assertEqual(m['grip']['counts']['off_target'],16)


if __name__=='__main__':
    unittest.main()
