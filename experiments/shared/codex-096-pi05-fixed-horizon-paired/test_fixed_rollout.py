from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

import fixed_plan as p
import fixed_rollout as r
import language_independent_checker as old


class FixedHorizon(unittest.TestCase):
    def test_selected_pairs_are_original(self):
        plan, entries = p.load()
        original, _, ids = old.inputs('068')
        self.assertEqual(len(plan['rows']), 96)
        self.assertEqual(sum(x['status']=='NC' for x in plan['rows']), 12)
        self.assertEqual(sum(x['horizon'] for x in plan['rows'] if x['status']=='planned'), 27720)
        for x in plan['rows']:
            self.assertIn(x['task_id'], (0, 1, 2))
            self.assertEqual(x['episode'], entries[x['variant_id']]['episode'])
            if x['condition'] in ('clean','paraphrase'):
                self.assertIn(x['variant_id'], ids)
                old_row = original[('clean:' if x['condition']=='clean' else '') + x['variant_id']]
                for key in ('suite','task_id','init_state_id','policy_seed'):
                    self.assertEqual(x[key], old_row[key])

    @patch.object(r, 'state_hash', return_value='a'*64)
    def test_live_policy_not_padded_after_done(self, _):
        obs = {k:np.zeros((256,256,3), np.uint8) for k in r.CAMERAS}
        obs.update(privileged_goal=True, condition_id=5)
        data = SimpleNamespace(time=0.)
        actions = []
        def predict(images, text, state):
            self.assertEqual(set(images), set(r.CAMERAS))
            self.assertEqual(state, {})
            return True, np.full(7, (len(actions)+1)/40), 1
        def step(action):
            actions.append(action[0]); data.time += .05
            return obs, 0, len(actions) in (2,3), {}
        env = SimpleNamespace(step=step, language_instruction='demo',
                              sim=SimpleNamespace(data=SimpleNamespace(_data=data)))
        frames = r.run_steps(env, obs, 40, predict)['frames']
        self.assertEqual(len(set(actions)), 40)
        self.assertEqual(frames[-1]['sim_s'], 2)
        self.assertEqual(sum(f['observed_hit'] for f in frames), 2)
        self.assertFalse(frames[-1]['observed_hit'])

    def test_proprio_only_no_task_state(self):
        images = {k:np.zeros((256,256,3), np.uint8) for k in r.CAMERAS}
        _, state = r.policy_view(dict(images, object_pose=3, robot0_eef_pos=np.zeros(3)))
        self.assertEqual(list(state), ['robot0_eef_pos'])


if __name__ == '__main__':
    unittest.main()
