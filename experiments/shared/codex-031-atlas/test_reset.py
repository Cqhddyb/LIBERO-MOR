import copy
import json
import math
import unittest

import numpy as np
from native_reset import HERE, measure, pairs, passed, summarize, verdict
from verify_reset import verify


class NativeReset(unittest.TestCase):
    def setUp(self):
        self.x = np.zeros((11,5,3)); self.x[:,:,2] = .95
        self.q = np.zeros((11,5,4)); self.q[:,:,0] = 1

    def sample(self):
        return dict(**measure(self.x,self.q,.9),contact=[],true_predicates=[],end='e'*64,trace='a'*64)

    def test_orientation_and_transient_excursions(self):
        self.q[1,1,0] = -1
        self.assertTrue(passed(self.sample()))
        self.x[3,3,0] = .0050001
        self.q[2,0,:2] = [math.cos(math.radians(3)),math.sin(math.radians(3))]
        self.assertEqual(self.sample()['moving'],[0,3])
        self.assertFalse(passed(self.sample()))
        self.x[7,2,2] = float('nan')
        with self.assertRaises(ValueError): self.sample()

    def test_start_rejections(self):
        r=self.sample()
        for change in [dict(true_predicates=[0]), dict(contact=[[0,3]]), dict(off_surface=[1]),
                       dict(end='0'*64),dict(exception='RuntimeError')]:
            self.assertFalse(verdict([r,dict(r,**change)])['accepted'])
        with self.assertRaises(ValueError): verdict([r])

    def test_registered_balance(self):
        ids=pairs()
        self.assertEqual(len({scene.start(i)['start_id'] for scene,i in ids}),20)
        self.assertEqual({i for _,i in ids},set(range(5)))
        with self.assertRaises(ValueError): summarize([])

    def test_receipt_negative_controls(self):
        doc=json.loads((HERE/'reset.json').read_bytes())
        self.assertEqual(verify(doc),doc['summary'])
        for k in ('rows','parsed','branch_order','summary'):
            bad=copy.deepcopy(doc)
            if k=='summary': bad[k]['branch_passes']+=1
            elif k=='rows': bad[k][1]=bad[k][0]
            elif k=='branch_order': bad[k].reverse()
            else: bad[k]-=1
            with self.assertRaises(ValueError): verify(bad)
