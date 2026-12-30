from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run319 as h


class TestControl(unittest.TestCase):
    def test_no_oracle(self):
        jobs = h.roster('pilot',h.PILOT)
        self.assertFalse({'torch','mujoco','robosuite','libero'} & set(sys.modules))
        self.assertIs(h.crossed.w,h.control.w)
        self.assertEqual(len(jobs),32)
        for i in range(0,32,4):
            t = jobs[i]
            j = h.control.job(t['source']['index'])
            self.assertEqual(j['scene'],t['scene'])
            self.assertEqual(h.card.names(j['scene']),[x+'_1' for x in h.control.cpu.scene(j['slot']).objects])
            a,b = h.score.GOALS[::1 if t['branch']=='ap-br' else -1]
            self.assertEqual([h.crossed.assignment(q) for q in jobs[i:i+4]],[(None,a),(None,b),(b,a),(b,b)])

    def test_idle_consumes_full_budget(self):
        jobs = h.roster('pilot',h.PILOT)
        actions = np.tile(h.crossed.WAIT,(840,1))
        actions[:280,-1] = h.crossed.GRIP
        self.assertEqual(h.crossed.modes(jobs[0],actions),['prefix','idle','unsupported'])
        self.assertEqual(h.crossed.modes(jobs[2],actions),['prefix','unsupported','unsupported'])
        with self.assertRaises(ValueError):
            h.crossed.modes(jobs[0],actions[:560])


if __name__=='__main__':
    unittest.main()
