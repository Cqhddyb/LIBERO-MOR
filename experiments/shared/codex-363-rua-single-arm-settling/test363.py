from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
import bench363 as b


def packet(case):
    values = b.native(case)
    return dict(steps=len(values),groups={'joint':dict(action_type='qpos',values=values,
                                                        mask=[[True]*9 for _ in values])})


class Tests(unittest.TestCase):
    def test_order(self):
        for name in b.CASES:
            self.assertEqual(b.accept(name,0,packet(name)),b.native(name))
            for x in b.native(name):
                self.assertEqual(x[7],-x[8])

    def test_missing_finger_or_mask(self):
        for field in ('values','mask'):
            cmd=packet('reach')
            cmd['groups']['joint'][field][0].pop()
            with self.assertRaises(ValueError): b.accept('reach',0,cmd)

    def test_budget_and_order(self):
        for t in [1,2,3,40,True]:
            with self.assertRaises(ValueError): b.accept('sequence',t,packet('sequence'))
        with self.assertRaises(ValueError): b.accept('tight',1,packet('tight'))
        with self.assertRaises(ValueError): b.accept('reach',1,packet('fingers'))
        self.assertEqual(b.accept('reach',39,packet('reach')),b.native('reach'))

    def test_no_auto_fix(self):
        for value in (False,.03,float('nan'),0):
            cmd = packet('reach')
            cmd['groups']['joint']['values'][0][8]=value
            with self.assertRaises(ValueError): b.accept('reach',0,cmd)
        cmd = packet('sequence')
        cmd['groups']['joint']['mask'][0][4] = 1
        with self.assertRaises(ValueError): b.accept('sequence',0,cmd)

    def test_finger_not_hidden_by_arm(self):
        q=b.native('fingers')[0]
        q[-1]=0.
        m=b.metrics('fingers',[{},dict(q=q)])
        self.assertTrue(m['arm_ok'])
        self.assertFalse(m['both'])
        self.assertAlmostEqual(m['finger_mm'],40)

    def test_legacy_main_only_not_used(self):
        for case in b.CASES:
            code = b.program(case)
            self.assertIn('execute_trajectory(',code)
            self.assertNotIn('move_joints',code)
            self.assertNotIn('secondary',code)
            self.assertNotIn('auxiliary',code)


if __name__=='__main__':
    unittest.main()
