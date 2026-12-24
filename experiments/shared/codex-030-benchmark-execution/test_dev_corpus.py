from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dev_corpus as c
from dev_collect import policy_tensors


class CorpusTests(unittest.TestCase):
    def test_same_keys_with_exact_replacements(self):
        d0, d1 = c.assignments('D0'), c.assignments('D1')
        self.assertEqual((len(d0), len(d1), len(set(d0)&set(d1)), len(c.ALL)), (120, 120, 60, 180))
        self.assertEqual([(*r[:2], r[-1]) for r in d0], [(*r[:2], r[-1]) for r in d1])
        for t in range(3):
            for a in 'AB':
                self.assertEqual(sum(k == t and l == 'swapped' and b == a for k, i, l, b in d1), 10)
        self.assertEqual([i for k, i, l, a in d1 if k == 0 and l == 'swapped' and a == 'A'],
                         [20, 25, 27, 28, 29, 30, 33, 35, 36, 38])
        for t, i in [(True, 20), (0, 19), (0, 40), (3, 20), (9, 20)]:
            with self.assertRaises(ValueError):
                c.directory((t, i, 'original', 'A'))

    def test_double_view_sensor_boundary(self):
        obs = dict(agentview_image=np.zeros((256,256,3), np.uint8),
                   robot0_eye_in_hand_image=np.full((256,256,3), 128, np.uint8),
                   robot0_eef_pos=[1.,0.,0.], robot0_eef_quat=[0.,0.,0.,1.],
                   robot0_gripper_qpos=[.1,.2], private='ignored')
        obs['agentview_image'][0, 0, 1] = 255
        views, s = policy_tensors(obs)
        self.assertEqual(views[0,1,-1,-1], 255)
        self.assertEqual(views[1,1,-1,-1], 128)
        self.assertEqual(s.dtype, np.float32)
        np.testing.assert_allclose(s, [1,0,0,0,0,0,.1,.2])

    def test_no_validation_or_partial_replay(self):
        ref = c.reference()
        rows = [dict(key=list(k), target=c.target_id(k), handover=v[0], frames=235,
                     files={f: f'{j:064x}' for f in ('images', 'state', 'action')}, cpu=True,
                     trace='a'*64, terminal='b'*64, state8='c'*64, raw_agrees=False)
                for j, (k, v) in enumerate(ref.items())]
        s = c.summarize(rows)
        for name in ('D0', 'D1'):
            data = s['conditions'][name]
            self.assertEqual((data['frames'], data['by_target']), (28200, [40]*3))
        for patch in [dict(key=rows[1]['key']), dict(key=[0,40,'original','A']), dict(cpu=False),
                      dict(raw_agrees=True), dict(frames=234), dict(state8='d'*64)]:
            with self.assertRaises(ValueError):
                c.summarize([dict(rows[0], **patch), *rows[1:]])
