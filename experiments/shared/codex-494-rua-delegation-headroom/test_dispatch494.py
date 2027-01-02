from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dispatch494 as d


class Prefix(unittest.TestCase):
    raw = b''.join(struct.pack('<7f', (t+1)/300, -(t+1)/500, .1, -.2, .4, .1, 1.) for t in range(280))

    def test_exact_outage_after_transport(self):
        for mode in d.MODES:
            for lost in (2,9):
                src,out = self.raw,d.transform(self.raw,mode,lost,True)[0]
                for t in range(129,129+lost):
                    self.assertEqual(out[t*28:t*28+8],bytes(8))
                for t in range(280):
                    self.assertEqual(src[t*28+8:t*28+28],out[t*28+8:t*28+28])

    def test_patch_uses_original_not_wire(self):
        for mode in d.MODES:
            a,b = (d.transform(self.raw,mode,9,z)[0] for z in (False,True))
            self.assertEqual(a[:146*28],b[:146*28])
            self.assertEqual(a[145*28:],self.raw[145*28:])
            for t in range(146,154):
                self.assertEqual(b[t*28:t*28+8],self.raw[(t-17)*28:(t-17)*28+8])

    def test_wrong_receiver(self):
        with self.assertRaises(ValueError):
            d.transform(self.raw,'mean',9,True,self.raw)
        with self.assertRaises(ValueError):
            d.transform(self.raw,'native',2,False)

    def test_wrong_point(self):
        a = dict(prefix_states='first',receipt=dict(prefix='abc'),motion=dict(signals=[1]*280,commands='A'))
        b = dict(a,motion=dict(signals=[1]*146+[2]*134,commands='B'))
        d.pair(a,b)
        for bad in (a,dict(b,prefix_states='other'),dict(b,receipt=dict(prefix='other'))):
            with self.assertRaises(ValueError):
                d.pair(a,bad)
        b['motion']['signals'][145] = 2
        with self.assertRaises(ValueError):
            d.pair(a,b)

    def test_roster(self):
        spec,_,_ = d.design()
        self.assertEqual(d.digest(spec),'2a91c383a94db62514ad0e0fee0d31e4040eeccdb3272ee744a781a403c17e13')
        self.assertEqual(len(set(d.base.keys(spec))),577)
        for pos in range(0,192,6):
            group = spec['jobs'][pos:pos+6]
            self.assertEqual([j['patch'] for j in group],[False,True]*3)
            self.assertEqual(len({j['proof']['suffix'] for j in group}),2)
            self.assertEqual(len({j['proof']['prefix'] for j in group}),3)


if __name__=='__main__':
    unittest.main()
