"""Synthetic transport tests only. No policy process or simulation."""
from pathlib import Path
import struct
import sys
import unittest
from copy import deepcopy

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[2]/'scripts')]
import vla_diag_rua_gain as g
import vla_diag_rua_gain_runtime as rt

ROW = struct.pack('<7f',1.,-.5,-0.,.125,-.75,.25,-.331)
HALF = struct.pack('<7f',.5,-.25,-0.,.125,-.75,.25,-.331)


def evidence(n=280, h=20):
    proposed = ROW*n
    applied = ROW*120+HALF*40+ROW*(n-160)
    trace = dict(commands=g.sha(applied),blocks=[])
    for t in range(0,n,h):
        s = g.sha(applied[28*t:28*(t+h)])
        trace['blocks'].append(dict(at=t,writer='direct' if t//h%2==0 else 'skill',applied=s,selected=s))
    w = g.proof('case',proposed,applied,trace['blocks'],h)
    return proposed,applied,trace,w


class Gain(unittest.TestCase):
    def test_exact_interval_across_block_boundaries(self):
        self.assertEqual(g.reference(ROW*44,118),(ROW*2+HALF*40+ROW*2,40))
        self.assertEqual(g.reference(b'\x00'*28,120),(b'\x00'*28,0))
        for n in (280,560):
            for h in (1,2,4,5,7,8,10,14,20):
                _,_,tr,w = evidence(n,h)
                self.assertEqual(sum(g.audit_filter({'key':'case'},tr,w,h).values()),40)

    def test_raw_validation_and_non_translation(self):
        for f in (float('nan'),float('inf'),1.01,-1.01):
            with self.assertRaises(ValueError):
                g.reference(struct.pack('<7f',f,0,0,0,0,0,0),120)
        raw,post,tr,_ = evidence()
        for k in (0,119*28,120*28+12,120*28+24,121*28,160*28,len(post)-1):
            bad = bytearray(post)
            bad[k] ^= 1
            with self.assertRaises(ValueError):
                g.proof('case',raw,bad,tr['blocks'],20)

    def test_false_receipts(self):
        _,_,tr,w = evidence()
        for wrong in [dict(w,key='wrong'),dict(w,blocks=w['blocks'][:-1]),dict(w,original=tr['commands'])]:
            with self.assertRaises(ValueError):
                g.audit_filter({'key':'case'},tr,wrong,20)
        for i,k in ((0,1),(6,0),(6,True),(6,21)):
            bad = deepcopy(w)
            bad['blocks'][i]['changed'] = k
            with self.assertRaises(ValueError):
                g.audit_filter({'key':'case'},tr,bad,20)

    def test_no_averaging_or_partial_group(self):
        def result(value):
            return dict(strict=value, low_impact=True, opposite=False, nominal20=True, protected=False,
                        ever_lost=False, lost_at_end=False)
        rows = [dict(pair=p, side=i, clean=result(i==1), gain=result(p=='a'), changed_ticks={'skill':40},
                     unchanged_proposals=True, matched_prefix=True) for p in ('a','b') for i in (0,1)]
        c = g.card(rows)
        self.assertEqual(c['transitions'],dict(retained=1,lost=1,gained=1,neither=1))
        self.assertEqual((c['clean']['both'],c['gain']['both']),(0,1))
        self.assertIsNone(c['clean']['lost_first'])
        for bad in (rows[1:],rows+rows,[]):
            with self.assertRaises(ValueError):
                g.card(bad)

    def test_direct_delegate_equivalence_and_absolute_clock(self):
        import numpy as np
        for n in (280,560):
            for h in (1,2,4,5,7,8,10,14,20):
                block = np.frombuffer(ROW*h,'<f4').reshape(h,7)
                chan = rt.Channel(h)
                ask = chan.wrap(lambda obs,cut:(block if obs else None,13))
                hand = chan.wrap(lambda obs,cut:(block,17))
                applied = bytearray()
                for k in range(n//h):
                    v, ns = ask(k%2,100)
                    self.assertEqual(ns,13)
                    if v is None:
                        self.assertEqual(chan.t,k*h)
                        v, ns = hand(None,100)
                        self.assertEqual(ns,17)
                    applied.extend(v.tobytes())
                self.assertEqual((chan.t,chan.original),(n,ROW*n))
                self.assertEqual(applied,ROW*120+HALF*40+ROW*(n-160))
                self.assertEqual(block.tobytes(),ROW*h)

    def test_do_not_accept_an_invalid_value_before_halving(self):
        import numpy as np
        c = rt.Channel(20)
        c.t = 120
        for x in (1.01,np.inf,np.nan):
            bad = np.zeros((20,7),np.float32)
            bad[0,0] = x
            with self.assertRaises(ValueError):
                c.wrap(lambda *_:(bad,1))(None,0)
        self.assertEqual(c.t,120)
        self.assertEqual(c.original,b'')


if __name__=='__main__':
    unittest.main()
