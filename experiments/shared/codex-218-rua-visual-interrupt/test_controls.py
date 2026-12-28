import copy
import unittest

import card218 as c
from card218 import panel as p


class Controls(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(len(set(c.schedule()['keys'])),128)
        self.assertEqual(len(c.historical()),9)
        self.assertEqual(c.locked(),c.sha(c.encode(c.schedule())))

    def test_layout(self):
        for i in range(0,16,2):
            a,b = [p.generate(k,0)[0] for k in (i,i+1)]
            self.assertEqual(a['graph'],b['graph'])
            self.assertEqual(a['box_y_mm'],-b['box_y_mm'])
            for k in (i,i+1):
                self.assertEqual(len({p.generate(k,g)[1].split('  (:language')[0] for g in range(4)}),1)

    def test_cross(self):
        self.assertNotEqual(p.question(0),p.question(1))
        for g in range(4):
            for w in (0,1):
                self.assertNotEqual(p.intent(g,w),p.intent(g,1-w))
                self.assertNotEqual(p.intent(g,w),p.intent(g^2,w))
                self.assertEqual(p.intent(g,w),p.intent(g^1,w))
        self.assertEqual(p.choice('INVALID'),'flush')
        for x in (None,'continue',1,''):
            with self.assertRaises(ValueError):
                p.choice(x)

    def test_history(self):
        a = dict(prefixes=[[150,'a','b'],[170,'a','z']],signals=[0]*280,contacts=[1]*280)
        b = copy.deepcopy(a)
        with self.assertRaises(ValueError):
            c.compare(a,b)
        b['prefixes'][1][1] = 'c'
        b['contacts'][150] = 0
        c.compare(a,b)
        b['contacts'][149] = 0
        with self.assertRaises(ValueError):
            c.compare(a,b)

    def test_at_cut(self):
        rows = [[0]*16 for _ in range(280)]
        rows[149][0] = 10000
        rows[150][0] = 10001
        self.assertIsNone(p.violations(rows,2))
        rows[149][1] = 1
        self.assertEqual(p.violations(rows,2),150)
        self.assertIsNone(p.violations(rows,0))
        rows[124][12] = 2
        self.assertEqual(p.violations(rows,0),125)

    def test_exclusions(self):
        screen = dict(reset='a'*64,contact=True,initial_zone=False,surface=True,shift_um=0,angle_mdeg=0)
        d = dict(screen=screen,plan=c.locked(),index=0,arms=[])
        self.assertEqual(c.group(0,d),[])
        with self.assertRaises(ValueError):
            c.report([d],True)
        with self.assertRaises(ValueError):
            c.report([d,dict(d,index=1)],True)
        screen['contact'] = False
        with self.assertRaises(ValueError):
            c.group(0,d)


if __name__=='__main__':
    unittest.main()
