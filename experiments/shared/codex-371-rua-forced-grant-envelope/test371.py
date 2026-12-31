"""No simulator. Tests logical bounds, command ordering and feedback cutoffs."""
from itertools import product
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read371 as r
import run371 as host


class TestLimits(unittest.TestCase):
    def test_unanswered_is_not_no(self):
        self.assertEqual(r.bounds([(False,None),(True,None)])['best'],[1,2])
        self.assertEqual(r.bounds([(False,None),(True,None)])['always_grant'],[0,2])
        self.assertRaises(ValueError,r.bounds,[(0,None)])
        self.assertRaises(ValueError,r.bounds,[(True,0)])

    def test_intervals_sharp(self):
        for observed in product(product((True,False),(True,False,None)),repeat=3):
            limits = r.bounds(observed)
            outputs = []
            for answers in product((True,False),repeat=sum(s is None for d,s in observed)):
                it = iter(answers)
                states = [(d,s if s is not None else next(it)) for d,s in observed]
                outputs.append(dict(always_grant=sum(s for d,s in states),best=sum(d or s for d,s in states),
                                    rescue=sum(s and not d for d,s in states),harm=sum(d and not s for d,s in states)))
            for k in outputs[0]:
                v = [x[k] for x in outputs]
                self.assertEqual(limits[k],[min(v),max(v)])

    def test_exact_reuse(self):
        self.assertEqual(r.kind(True,True),'observed')
        self.assertEqual(r.kind(True,False),'observed')
        self.assertEqual(r.kind(False,False),'identical')
        self.assertEqual(r.kind(False,True),'missing')
        self.assertRaises(ValueError,r.kind,None,True)

    def test_control_zero_based(self):
        for t in (223,241,253,255,280):
            z,who = [850000],[]
            controls = host.commands(z,who,[1]*280,[0]*280)
            result = []
            for i,u in enumerate(controls):
                result.append(u)
                z.append(850000 if i+1<t else 950000)
            k = min(t,255)
            self.assertEqual(result,[0]*k+[1]*(280-k))
            self.assertEqual(''.join(who),'S'*k+'B'*(280-k))

    def test_stale_sensor(self):
        it = host.commands([123],[],[1]*280,[0]*280)
        next(it)
        self.assertRaises(ValueError,next,it)

    def test_signed_error(self):
        for x,expected in [(-20001,'short'),(-20000,'other_gate'),(20000,'other_gate'),(20001,'overshoot')]:
            self.assertEqual(r.bucket(False,True,x),expected)
            self.assertEqual(r.bucket(False,False,x),'no_target_contact')
        self.assertEqual(r.bucket(True,True,0),'strict')

    def test_depth_alone_is_not_release(self):
        import direction371 as probe
        data = [[0]*14+[7,0] for _ in range(280)]
        for row in data[110:130]:
            row[0] = 120000
            row[12] = 1
        x = probe.band(data,0,100000,241)
        self.assertTrue(x['ever20'])
        self.assertFalse(x['ever_clear20'] or x['final'])
        data[129][0] += 1
        self.assertFalse(probe.band(data,0,100000,None)['ever20'])
        for row in data[-20:]:
            row[4] = -80000
        y = probe.band(data,1,100000,None)
        self.assertTrue(y['final_clear20'])
        self.assertEqual(y['signed_um'],-20000)
        data[-1][14] = 3
        self.assertFalse(probe.band(data,1,100000,None)['final_clear20'])

    def test_public_height_not_simulator_position(self):
        def packet(y):
            return dict(robot0_eef_pos=[0.,0.,y])
        def step(u):
            return packet(.7),None,None,None
        class Command:
            def tobytes(self):
                return b'Z'
        robot = SimpleNamespace(step=step)
        monitor = SimpleNamespace(env=SimpleNamespace(env=robot))
        with host.heights(monitor,packet(.9)) as z:
            for _ in range(280):
                robot.step(Command())
        self.assertEqual(z,[900000]+[700000]*280)
        self.assertIs(robot.step,step)


if __name__=='__main__':
    unittest.main()
