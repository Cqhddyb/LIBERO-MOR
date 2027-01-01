"""Trusted sensor sentinel. No simulator or file inputs."""
from hashlib import sha256
import numpy as np


def reply(obs, role):
    # Re-encode what the policy actually received; an identical pose is not an instance ID.
    text = obs['instruction'].encode('utf8')
    state = np.concatenate([obs['robot0_eef_pos'], obs['robot0_eef_quat'], obs['robot0_gripper_qpos']])
    packet = (len(text).to_bytes(4, 'little') + text + obs['agentview_image'].tobytes()
              + obs['robot0_eye_in_hand_image'].tobytes() + state.astype('<f4').tobytes())
    key = sha256(packet).digest()
    result = []
    for i in range(20):
        marker = sha256(role + key + bytes([i])).digest()
        result.append([(.25 if role == b'skill' else -.125) + (marker[0]-128)/2048,
                       *((n-128)/256 for n in marker[1:7])])
    return np.array(result, dtype=np.float32)


class Policy:
    def reset(self):
        self.calls = 0

    def predict(self, obs):
        self.calls += 1
        return reply(obs, b'direct') if self.calls % 4 == 2 else None
