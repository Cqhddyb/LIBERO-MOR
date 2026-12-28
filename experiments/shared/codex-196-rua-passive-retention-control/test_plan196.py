import unittest
import numpy as np

import run196 as r
from run196 import fixed as f,host


def obs():
    return dict(robot0_eef_pos=np.zeros(3),robot0_eef_quat=np.array([0.,0.,0.,1.]),robot0_gripper_qpos=np.zeros(2))


def source(grip):
    x = np.full((560,7),.2,dtype=np.float32)
    x[279,6] = grip
    return x


class HoldAfterSkill(unittest.TestCase):
    def test_all_first_segments(self):
        jobs,pin = r.p.locked()
        self.assertEqual(pin,'76b6e6af370f8d06400c3b07ee0bd4e7882de02f7d6346001073fef4e61d15f3')
        self.assertEqual(len({j['key'] for j in jobs}),22)
        self.assertEqual(sorted(i for s in range(-1,4) for i in r.p.slots(s)),list(range(22)))
        original = [r.p.events(i,d['physical']) for i,d in r.records().items()]
        self.assertEqual(sum(d['first_local'] for d in original),22)
        self.assertEqual(sum(d['first_final'] for d in original),12)

    def test_preserve_signed_gripper_and_full_duration(self):
        for g in (-.875,.75,-0.):
            x = source(g)
            tape = f.hold(x,host.digest(x),host.digest(x[:280]))
            self.assertEqual(x[:280].tobytes(),tape[:280].tobytes())
            self.assertFalse(np.any(tape[280:,:6]))
            self.assertEqual(tape[280:,6].tobytes(),280*x[279,6].tobytes())
            sent = []
            def step(u):
                sent.append(u)
                return obs()
            record = f.execute('dual',obs(),step,tape)
            self.assertEqual(np.stack(sent).tobytes(),tape.tobytes())
            self.assertEqual((record['grants'],record['direct_blocks'],record['confirmed']),(28,28,560))
            self.assertEqual(record['commands'],host.digest(tape))

    def test_duplicate_or_wrong_tape(self):
        x = source(-1.)
        h = host.digest(x[:280])
        self.assertRaises(ValueError,f.hold,x,'0'*64,h)
        t = f.hold(x,host.digest(x),h)
        self.assertRaises(ValueError,f.hold,t,host.digest(t),h)
        t[345,6] = 1.
        self.assertRaises(ValueError,f.execute,'dual',obs(),lambda u:self.fail(),t)

    def test_never_resend(self):
        x = source(-.125)
        t = f.hold(x,host.digest(x),host.digest(x[:280]))
        seen = []
        def step(u):
            seen.append(u)
            if len(seen)==281:
                raise OSError('unconfirmed')
            return obs()
        self.assertRaises(OSError,f.execute,'dual',obs(),step,t)
        self.assertEqual(len(seen),281)
