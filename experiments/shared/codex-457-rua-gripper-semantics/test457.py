"""Synthetic command controls only. No real actuator or source tape required."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run457 as run
from run457 import g,grip


class Grip(unittest.TestCase):
    def setUp(self):
        self.x = np.zeros((9,7),dtype='<f4')
        self.x[:,0] = np.linspace(-1,1,9)
        self.x[:,6] = [-1,-.5,-.49,-.01,-0.,.01,.49,.5,1.]

    def test_half_away_from_zero(self):
        y = grip.transform(self.x,'nearest3')
        self.assertEqual(y[:,6].tolist(),[-1,-1,0,0,0,0,0,1,1])
        c = grip.verify(self.x,y,'nearest3')
        self.assertEqual(c['direction'],dict(ticks=4,first=3))
        self.assertEqual(c['bytes_changed']['ticks'],c['numeric']['ticks']+1)

    def test_sign_and_polarity(self):
        for mode,count in [('sign',0),('reverse',8)]:
            raw = self.x.tobytes()
            y = grip.transform(self.x,mode)
            self.assertEqual(grip.verify(self.x,y,mode)['direction']['ticks'],count)
            self.assertEqual(self.x.tobytes(),raw)
            self.assertEqual(y[:,:6].tobytes(),self.x[:,:6].tobytes())
            self.assertFalse(np.shares_memory(self.x,y))

    def test_undetectable_numeric_drift_is_detected(self):
        for i in [4,6]:
            y = grip.transform(self.x,'sign')
            y[4,i] = -0.
            self.assertRaises(ValueError,grip.verify,self.x,y,'sign')

    def test_malformed(self):
        for bad in [self.x.tolist(),self.x[:0],self.x[:,:6],self.x.astype('float64'),self.x*2,self.x+np.nan]:
            self.assertRaises(ValueError,grip.transform,bad,'reverse')
        self.assertRaises(ValueError,grip.transform,self.x,'other')

    def test_no_repeated_assignment(self):
        plan = g.read(g.HERE/'plan.json')
        g.verify(plan)
        self.assertEqual(g.digest(plan),run.PLAN)
        self.assertEqual(len(run.unique(plan)),10)
        bad = deepcopy(plan)
        bad['entries'][1]['owner'] = ['treatment',1]
        self.assertRaises(ValueError,g.verify,bad)
        with TemporaryDirectory() as tmp:
            place = Path(tmp).resolve()
            g.fresh(place,plan)
            (place/plan['unique_treatments'][-1]).mkdir()
            self.assertRaises(ValueError,g.fresh,place,plan)

    def test_alias_when_same_native_bytes(self):
        x = self.x.copy()
        x[:,6] = .75
        keys = [g.key('a'*64,grip.commitment(grip.transform(x,m))) for m in grip.MODES]
        self.assertEqual(keys[0],keys[1])
        self.assertNotEqual(keys[0],keys[2])


if __name__=='__main__':
    unittest.main()
