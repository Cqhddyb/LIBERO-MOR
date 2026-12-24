"""Interface fixture, NOT a trained model. Copy and replace Policy and INTERFACE locally."""

import numpy as np

INTERFACE = dict(
    name='open_hold_fixture',
    revision='example-v1',
    horizon=5,
    wrist=True,
    uses_proprio=True,
    uses_language=True,
)


class Policy:
    def reset(self):
        # Clear recurrent state, internal queues and randomness here, once per episode.
        pass

    def predict(self, obs):
        # Required: agentview_image. Optional groups, if enabled: robot0_eye_in_hand_image,
        # instruction, and (robot0_eef_pos, robot0_eef_quat, robot0_gripper_qpos).
        # Return an executable prefix, not a longer native chunk. No extra simulator steps.
        actions = np.zeros((INTERFACE['horizon'], 7), dtype=np.float32)
        actions[:, -1] = -1.0  # keep open; this fixture does not try to solve the task
        return actions
