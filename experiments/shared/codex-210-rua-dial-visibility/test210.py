from copy import deepcopy
import unittest

import numpy as np

import render210 as run
from render210 import audit as c, lamp


def fake(i):
    meta,job,_,_,motion = c.sources()[i]
    frames = []
    for t in c.TICKS:
        truth = job['initial'] if t==0 else motion['events']['truth'][t-1]
        on = truth=='1'
        views = {k:dict(rgb=['0'*64,truth*64,'0'*64],pixels=int(on)) for k in lamp.CAMERAS}
        frames.append(dict(tick=t,truth=truth,alpha=float(on),views=views))
    return dict(source=meta,replay=meta['motion'],frames=frames)


class Visibility(unittest.TestCase):
    def test_isolation(self):
        group = np.array([0,1,2,3,4,1],dtype=int)
        allowed = np.zeros(6,np.uint8)
        before = group.copy()
        with self.assertRaises(RuntimeError):
            with lamp.isolated_group(group,5,allowed):
                self.assertEqual(allowed[group].tolist(),[0,0,0,0,0,1])
                raise RuntimeError
        self.assertFalse(allowed.any())
        np.testing.assert_array_equal(before,group)
        with self.assertRaises(ValueError),lamp.isolated_group(np.arange(6),2,allowed):
            self.fail('no unused group')
        self.assertRaises(ValueError,lamp.capture,None,None,None,'agentview','enable-everything')

    def test_pixel_not_channel(self):
        a = np.zeros((256,256,3),np.uint8)
        b = a.copy()
        b[0,0,:] = 255
        self.assertEqual(lamp.compare(a,b,a)['pixels'],1)
        self.assertRaises(ValueError,lamp.compare,a,b,b)
        self.assertRaises(ValueError,lamp.compare,a,b[:30],a)

    def test_no_unknown_source(self):
        self.assertEqual(c.locked(),run.PLAN)
        rows = [fake(i) for i in range(12)]
        doc = c.report(rows)
        self.assertEqual([doc['frames'],doc['view_pairs'],doc['prefix_deduplicated_view_pairs']],[36,72,48])
        self.assertEqual(doc['alpha_vs_on_mismatch'],[])
        self.assertRaises(ValueError,c.report,rows[:-1])
        self.assertRaises(ValueError,c.report,rows[::-1])
        self.assertRaises(ValueError,c.check,12,rows[0])
        self.assertRaises(ValueError,c.check,0,rows[0],bytes(3*2*3*256*256*3))

    def test_actual_lamp_not_inferred(self):
        rows = [fake(i) for i in range(3)]
        rows[2]['frames'][-1]['alpha'] = 1.
        self.assertEqual(c.report(rows,True)['alpha_vs_on_mismatch'],[[2,560]])
        rows[2]['frames'][1]['alpha'] = 0.
        self.assertRaises(ValueError,c.report,rows,True)

    def test_preserve_original_alpha_gate(self):
        for alpha in (-1.,2.,float('nan')):
            row = fake(0)
            row['frames'][0]['alpha'] = alpha
            with self.assertRaisesRegex(ValueError,'alpha outside'):
                c.check(0,row)

    def test_closed_pilot(self):
        doc = c.rejection()
        self.assertEqual([f['alpha'] for f in doc['frames']],[-1.]*3)
        self.assertRaises(ValueError,run.diagnose,c.HERE,{},c.HERE)

    def test_corrupt_or_stale(self):
        row = fake(0)
        for k,v in [('tick',280),('truth','1'),('alpha',True)]:
            bad = deepcopy(row)
            bad['frames'][0][k] = v
            self.assertRaises(ValueError,c.check,0,bad)
        for k,v in [('pixels',1),('rgb',['a'*64,'0'*64,'0'*64])]:
            bad = deepcopy(row)
            bad['frames'][0]['views']['agentview'][k] = v
            self.assertRaises(ValueError,c.check,0,bad)
