"""Only synthetic packets and artificial actuators; no resets, weights or rendering."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import native446 as a
from native446 import run as r
import numpy as np


class Camera:
    def __init__(self):
        self.reads = []
        self.frames = {k:np.random.default_rng(i).integers(0,256,(256,256,3),np.uint8)
                       for i,k in enumerate(r.view.CAMERAS)}
        self.screen = dict(rgb={k:r.sha(v.tobytes()) for k,v in self.frames.items()})

    def capture(self,key):
        self.reads.append(key)
        return self.frames[key]


class Fake:
    def __init__(self,h):
        self.steps = []
        self.h = h
        self.sent = 0

    def send_bytes(self,blob):
        if self.sent == 0:
            assert blob == r.RESET
            self.answer = b'{"reset": true}\n'
        else:
            x = np.arange(self.h*7,dtype='f').reshape(self.h,7)/110
            x[:,6] = -1 if self.sent%2 else 1
            self.answer = json.dumps(dict(chunk=x.tolist(),ms=.000001)).encode()+b'\n'
        self.sent += 1

    def poll(self,t):
        return t > 0

    def recv_bytes(self,n):
        return self.answer


def public():
    return dict(robot0_eef_pos=np.arange(3),robot0_eef_quat=np.arange(4),robot0_gripper_qpos=np.arange(2),
                seed=123, privileged='forbidden')


class Checks(unittest.TestCase):
    def test_axes_and_state_inclusion(self):
        from vla_diag import encode
        cam = Camera()
        msg = r.packet(public(),'plain',cam.capture)
        r.validate_packet(msg,'plain',cam.screen)
        obs = dict(public(),instruction='plain')
        for k,v in zip(r.VIEWS,cam.frames.values()):
            obs[k] = np.flipud(v).copy()
        self.assertEqual(msg,encode(obs,dict(uses_language=True,uses_proprio=True,rgb_views=list(r.VIEWS))))
        self.assertNotIn(b'forbidden',msg)
        with self.assertRaises(ValueError):
            r.validate_packet(msg,'different',cam.screen)
        with self.assertRaises(ValueError):
            r.validate_packet(r.packet(public(),'plain',lambda k:cam.frames[k][::-1]),'plain',cam.screen)

    def test_deadline_and_last_chunk(self):
        for h, count, unused in [(10,28,0),(12,24,8)]:
            cam = Camera()
            fake = Fake(h)
            def step(x):
                fake.steps.append(x.tobytes())
                return public()
            with TemporaryDirectory() as folder:
                tape, stats = r.control(Path(folder),public(),'hold',step,cam,h,fake)
                self.assertEqual(len(list(Path(folder).glob('*.spent'))),count+1)
            self.assertEqual(tape,b''.join(fake.steps))
            self.assertEqual(len(tape),280*28)
            self.assertEqual([*r.view.CAMERAS]*count,cam.reads)
            self.assertEqual(a.clocks(stats,h)['unused'],unused)
            self.assertEqual(fake.sent,count+1)
            stats['wait_ns'] += 1
            with self.assertRaises(ValueError): a.clocks(stats,h)
            stats['wait_ns'] -= 1
            stats['queries'][-1]['used'] += 1
            with self.assertRaises(ValueError): a.clocks(stats,h)

    def test_reject_bad_proposal(self):
        for x in [np.zeros((11,7)),np.full((12,7),1.1),np.full((12,7),np.nan)]:
            with self.assertRaises(ValueError):
                r.decode(json.dumps(dict(chunk=x.tolist(),ms=5)).encode()+b'\n',12)
        with self.assertRaises(ValueError): r.transport([bytes(12*28)]*24,b'X'+bytes(280*28-1),12)

    def test_permanent_key(self):
        cat, plan = a.design()
        for m in a.MODELS:
            self.assertEqual(a.rows(plan,m,'pilot')+a.rows(plan,m,'rest'),plan['jobs'][m])
            self.assertEqual(len(a.rows(plan,m,'pilot')),4)
            for j in plan['jobs'][m]:
                meta = a.task.generate(j['index'],j['role'])[0]
                self.assertEqual(j['request'],meta['request'])
                self.assertEqual(j['seed'],meta['seed'])
                self.assertEqual(j['key'],a.digest([a.task.VERSION,plan['profiles'][m]['identity'],meta['request']]))
        self.assertFalse({'mujoco','libero','robosuite','torch'} & set(sys.modules))

if __name__ == '__main__': unittest.main()
