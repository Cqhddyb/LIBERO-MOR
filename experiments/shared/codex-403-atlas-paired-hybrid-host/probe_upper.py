"""Transport probe, not a task policy. Delegate every other 20-tick interval."""
import numpy as np


class Policy:
    def reset(self):
        self.calls = 0

    def predict(self, obs):
        if set(obs) != {'instruction','agentview_image','robot0_eye_in_hand_image','robot0_eef_pos',
                        'robot0_eef_quat','robot0_gripper_qpos'}:
            raise ValueError('unexpected policy input')
        self.calls += 1
        if self.calls % 2 == 0:
            return None
        action = np.array([.00125,-.0025,.00375,-.0005,.00075,-.001,-.375],np.float32)
        return np.tile(action,(20,1))
