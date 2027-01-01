from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
import oft449 as t


class TestTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = t.helper()

    def setUp(self):
        self.obs = {k:np.zeros(s, np.uint8 if len(s)==3 else np.float32) for k,s in t.FIELDS.items()}
        self.obs['robot0_eef_quat'][3] = 1
        self.obs['instruction'] = 'move the item'
        self.out = np.tile(np.array([.2,-.8,1.2,0,.01,0,.1], dtype=np.float32), (8,1))
        self.out[1,-1] = .8
        self.calls = []

        def ask(cfg, model, obs, text, **kw):
            self.calls.append((cfg.unnorm_key, set(obs), text))
            return self.out

        def gripper(y, binarize):
            if not binarize:
                raise ValueError('expected original gripper conversion')
            y[-1] = np.sign(2*y[-1]-1)
            return y

        def invert(y):
            y[-1] *= -1
            return y
        self.a = NS(cfg=NS(unnorm_key=t.STATS, num_open_loop_steps=8, num_images_in_input=2, use_proprio=True,
                          center_crop=True, use_l1_regression=True, use_film=False, use_diffusion=False,
                          load_in_4bit=False, load_in_8bit=False), unnorm_key=t.STATS, model=NS(norm_stats={t.STATS:{}}),
                    num_open_loop_steps=8, processor=1, action_head=1, proprio_projector=1, noisy_action_projector=None,
                    _get_action=ask, _normalize_gripper_action=gripper, _invert_gripper_action=invert)

    def test_history(self):
        self.assertEqual(len(t.reference()), 8)
        self.assertFalse({'libero','robosuite','mujoco'} & set(sys.modules))

    def test_rotation_and_state(self):
        self.obs['agentview_image'][3,4,1] = 55
        self.obs['robot0_eye_in_hand_image'][8,9,2] = 127
        self.obs['robot0_eef_quat'][:] = [0,1,0,0]
        x, text = t.prepare(self.api, self.obs)
        self.assertEqual(x['full_image'][252,251,1], 55)
        self.assertEqual(x['wrist_image'][247,246,2], 127)
        np.testing.assert_allclose(x['state'], [0,0,0,0,np.pi,0,0,0])
        self.assertEqual(text, self.obs['instruction'])

    def test_proposal(self):
        for text in ('kitchen', 'study', 'main'):
            y = t.predict(self.api, self.a, dict(self.obs, instruction=text))
            self.assertEqual(self.calls[-1], (t.STATS,{'full_image','wrist_image','state'},text))
            self.assertEqual((y.shape,y.dtype), ((8,7),np.float32))
            np.testing.assert_array_equal(y[:,:6], self.out[:,:6].clip(-1,1))
            self.assertEqual(y[:2,6].tolist(), [1,-1])
        self.assertEqual(len(self.calls), 3)

    def test_unauthorized_input(self):
        for extra in (dict(suite='libero_10'), dict(task=1), dict(robot0_eef_quat=np.zeros(4,dtype='f')),
                      dict(robot0_eef_pos=np.zeros(3)), dict(instruction='')):
            with self.assertRaises(ValueError):
                t.predict(self.api, self.a, dict(self.obs, **extra))
        self.assertFalse(self.calls)

    def test_no_fallback(self):
        for target, key, value in ((self.a,'unnorm_key','libero_object'), (self.a.cfg,'unnorm_key','libero_10'),
                                   (self.a.model,'norm_stats',{}), (self.a.cfg,'use_proprio',False)):
            old = getattr(target,key)
            setattr(target,key,value)
            with self.assertRaises(ValueError):
                t.predict(self.api,self.a,self.obs)
            setattr(target,key,old)
        self.assertFalse(self.calls)

    def test_reject_bad_raw_rows(self):
        for self.out in (np.zeros((7,7)),np.zeros((9,7)),np.zeros((8,8)),np.full((8,7),np.nan)):
            with self.assertRaises(ValueError):
                t.predict(self.api,self.a,self.obs)


if __name__ == '__main__':
    unittest.main()
