import unittest
import run294 as r
from run294 import motion as m


class Transport(unittest.TestCase):
    def test_lock(self):
        jobs = r.roster()
        self.assertEqual(m.pin(jobs),'eeecd8c1900bf869b4f94b9cb7b687b5c377525c4ca52c4e1cc9df3c8fdfc327')
        self.assertEqual(r.order('pilot')['ids']+r.order('rest','1'*64,'2'*64)['ids'],list(range(600)))
        for phase,pilot,ledger in (('rest',None,'1'*64),('rest','1'*64,None),('rest','1'*64,r.PILOT),
                                   ('pilot','1'*64,None)):
            self.assertRaises(ValueError,r.order,phase,pilot,ledger)

    def setUp(self):
        self.stationary = [[0.,0.,0.]]*4
        self.carried = self.stationary[:3]+[[.10,0.,.03]]
        self.channels = {k:m.reduce_motion(self.carried if k in ('a','basket') else self.stationary,
                         self.stationary[-1]) for k in m.BODIES}
        self.touch = dict.fromkeys(m.BODIES,'000')
        self.touch['basket'] = '333'

    def test_boundary_and_anchor(self):
        flags = m.diagnose(self.channels,self.touch,'basket','003')
        self.assertEqual((flags['joint_no_grip'],flags['joint'],flags['by_body']['basket']['carry']),(True,3,3))
        self.assertEqual(self.channels['basket']['bits'],'007')
        self.assertEqual(self.channels['basket']['end_xy_um'],100000)
        self.assertEqual(self.channels['basket']['final_xy_um'],0)
        self.touch['a'] = '333'
        self.assertFalse(m.diagnose(self.channels,self.touch,'basket','003')['joint_no_grip'])

    def test_not_proof(self):
        for s in ('001','002','330'):
            self.assertIsNone(m.diagnose(self.channels,self.touch,'basket',s)['joint'])
        self.touch['basket'] = '033'
        self.assertIsNone(m.diagnose(self.channels,self.touch,'basket','333')['joint'])

    def test_not_separate_peaks(self):
        p = self.stationary[:2]+[[0.,0.,.1],[.15,0.,0.]]
        self.channels['a'] = m.reduce_motion(p,p[-1])
        self.assertIsNone(m.diagnose(self.channels,self.touch,'basket','333')['joint'])

    def test_bad_data(self):
        self.assertRaises(ValueError,m.reduce_motion,self.carried,[0.,0.,float('nan')])
        self.assertRaises(ValueError,m.diagnose,self.channels,self.touch,'basket','3333')
        self.channels['basket']['peak_xy_um'] = 0
        self.assertRaises(ValueError,m.diagnose,self.channels,self.touch,'basket','333')

    def test_fine_boundary(self):
        p = self.stationary[:3]+[[.09999997,0.,.03]]
        d = m.reduce_motion(p,p[-1])
        self.assertEqual(d['peak_xy_um'],100000)
        self.assertIsNone(m.events(d,'333')[0]['carry'])
        self.assertEqual(m.events(d,'333')[0]['lift'],3)


if __name__=='__main__':
    unittest.main()
