import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pads487 as s


class Pads(unittest.TestCase):
    def sample(self):
        rows = []
        for (task,i),h in s.references().items():
            obs = []
            for mug,side,gap in s.ORDER:
                raw,monitor = [[0]*4,[0]*4],[0,0]
                if gap<0:
                    raw[s.CUPS.index(mug)][side*2-1] = 2
                    monitor[s.CUPS.index(mug)] = side
                obs.append(dict(mug=mug,side=side,gap_um=gap,raw=raw,monitor=monitor,advanced=False,
                                state=hashlib.sha256(str(len(obs)).encode()).hexdigest()))
            rows.append(dict(task=task,slot=i,handover=h,observations=obs))
        return dict(schema=s.SCHEMA,grant=s.pin(),rows=rows)

    def test_both_sides_and_body(self):
        r = self.sample()['rows'][0]['observations'][0]
        for a in range(16):
            r['raw'][0] = [(a>>i)&1 for i in range(4)]
            r['monitor'][0] = int(bool(a&3)) + 2*int(bool(a&12))
            d = s.decode_record(r)
            self.assertTrue(d['agreement'])
            self.assertEqual(d['pad'], bool(a&2))
            self.assertEqual(d['opposite'], bool(a&12))
        r['monitor'][1]=1
        self.assertFalse(s.decode_record(r)['agreement'])

    def test_coverage(self):
        doc = self.sample()
        result = s.report(doc)
        self.assertEqual(result['overlap']['detected'],40)
        self.assertEqual(result['gap']['false_indications'],0)
        doc['rows'][0]['observations'][0]['raw'][0] = [0]*4
        self.assertEqual(s.report(doc)['overlap']['false_indications'],1)
        doc['rows'][0]['observations'].reverse()
        with self.assertRaises(ValueError):
            s.report(doc)

    def test_no_dynamic_step_or_malformed_field(self):
        r = self.sample()['rows'][0]['observations'][0]
        for key,value in [('advanced',True),('side',True),('monitor',[True,0]),('gap_um',0),('raw',[[0],[0]])]:
            with self.assertRaises(ValueError):
                s.decode_record(dict(r,**{key:value}))

    def test_gap(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest('synthetic geometry needs numpy')
        half=np.array([.008,.004,.008])
        v = np.array([[.05,.26,-.02],[.09,.34,.08]])
        for sign in (-1,1):
            pad = np.array([0.,.04*sign,0.])
            for gap in s.GAPS:
                delta=s.outside_delta(pad,-pad,np.eye(3),half,v,gap)
                self.assertAlmostEqual(min((v+delta)[:,1]*sign)-.044,gap/1e6)
