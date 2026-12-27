import unittest

import numpy as np

import design165 as x
from design165 import score
from run165 import camera_state


class Switch(unittest.TestCase):
    def test_gain_and_loss(self):
        y=np.ones((4,7));z=y[1:].copy();z[0,6]=0.
        row=score.measure(True,y,-y,y[1:],z)
        report=score.summarize([row])
        self.assertEqual(report['first_four']['changes']['old_to_switch']['lost'],4)
        self.assertEqual(report['last_three']['changes']['switch_to_updated']['gained'],3)
        self.assertEqual(report['last_three']['changes']['updated_to_stale']['lost'],1)
        self.assertEqual(report['changed'],1)

    def test_open_and_clip(self):
        y=-np.ones((4,7));y[0,6]=1.
        row=score.measure(False,y,y,y[1:],2*y[1:])
        report=score.summarize([row])
        self.assertEqual(report['last_three']['counts']['old']['correct'],3)
        self.assertEqual(report['first_four']['counts']['old']['correct'],3)
        self.assertEqual(report['changed'],0)

    def test_one_sensor_only(self):
        rgb=np.arange(6);state=np.arange(48,dtype=np.float32).reshape(6,8)
        rows,_=camera_state((rgb,state,None,'x'),0,2)
        self.assertEqual([r[0] for r in rows],[2,3,3])
        self.assertTrue(np.array_equal(rows[2][1],np.r_[state[3,:6],state[2,6:]]))
        state[3]=state[2]
        with self.assertRaises(ValueError):
            camera_state((rgb,state,None,'x'),0,2)

    def test_malformed(self):
        y=np.ones((4,7))
        with self.assertRaises(ValueError):
            score.measure(True,y,y,y,y)
        row=score.measure(True,y,y,y[1:],y[1:]);row['correct']['stale']='011'
        with self.assertRaises(ValueError):
            score.validate(row)

    def test_bound(self):
        self.assertEqual(len(x.original()),36)
        for h in x.d.MODELS:
            a=x.plan(h,True);b=x.plan(h,False)
            self.assertEqual(a['ids']+b['ids'],x.d.ids(h))
            self.assertEqual(a['seeds'],[61682,61802])
            for q,s in x.EDGES.values():
                self.assertIn(q,x.d.STARTS)
                self.assertNotIn(s,x.d.STARTS)
                self.assertNotIn(s+1,x.d.STARTS)
                self.assertLessEqual(s+4,q+10)

    def test_noise_log_uses_digest_bytes(self):
        from hashlib import sha256
        from run165 import stream_pins
        raw={61:b'a',181:b'b'}
        stream=sha256()
        calls={}
        for t,v in raw.items():
            entry=sha256(v).digest()
            stream.update(entry)
            calls[t]=sha256(entry).hexdigest()
        actual=stream_pins({t:sha256(v).hexdigest() for t,v in raw.items()})
        self.assertEqual(actual,(stream.hexdigest(),calls))
        self.assertNotEqual(actual[0],sha256(b'ab').hexdigest())
