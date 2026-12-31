from itertools import product
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_execution_contrasts as x


def example(bits):
    return [None if b=='?' else dict(mode=k,strict=b=='1',touched=True,
           signed_um=0 if b=='1' else (20001 if i==1 else -20001))
           for i,(k,b) in enumerate(zip(x.MODES,bits))]


class Signatures(unittest.TestCase):
    def test_all_patterns(self):
        for signs in product('01',repeat=4):
            s = ''.join(signs)
            r = x.single(example(s))
            self.assertEqual(r['signature'],s)
            self.assertEqual(r['possible'],[s])
            self.assertIs(r['opposing_errors'],True if s=='1001' else None)

    def test_missing_and_ranges(self):
        r = x.single(example('10?0'))
        self.assertEqual(r['possible'],['1000','1010'])
        self.assertIsNone(r['attenuated_um'])
        z = x.counts([x.single(example('1001')),r,x.single(example('10?1'))])
        self.assertEqual(z['signatures']['1001'],[1,2])
        self.assertEqual(z['observed_opposing'],1)
        self.assertRaises(ValueError,x.single,example('10??'))

    def test_mechanism_not_assumed(self):
        for changes in (dict(touched=False),dict(signed_um=20000),dict(signed_um=-30000)):
            group = example('1001')
            group[1].update(changes)
            self.assertIs(x.single(group)['opposing_errors'],False)
        self.assertRaises(ValueError,x.single,example('1001')[::-1])
        self.assertRaises(ValueError,x.summarize,[dict(index=8,role=0)],'')


if __name__=='__main__':
    unittest.main()
