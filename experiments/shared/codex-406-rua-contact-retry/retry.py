"""Take over after 160 ticks. No knowledge of the skill condition, job, or environment."""
from hashlib import sha256
from pathlib import Path
from direct import Policy as Motor


def packet(obs):
    text = obs['instruction'].encode('utf8')
    fields = ('agentview_image', 'robot0_eye_in_hand_image', 'robot0_eef_pos',
              'robot0_eef_quat', 'robot0_gripper_qpos')
    return len(text).to_bytes(4, 'little') + text + b''.join(obs[k].tobytes() for k in fields)


class Policy(Motor):
    def predict(self, obs):
        t = self.index
        super().predict(obs)
        if t == 120:
            self.before = packet(obs)
        if t < 160:
            return None
        if t == 160:
            current = packet(obs)
            # Archive exactly the public decision inputs. Never look up any previous trial.
            name = sha256(current).hexdigest()
            with (Path(__file__).parent / 'observations' / name).open('xb') as out:
                out.write(self.before + current)
        return self.proposal[t-40:t-20].copy()
