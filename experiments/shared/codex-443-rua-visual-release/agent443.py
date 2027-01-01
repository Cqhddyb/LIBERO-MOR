"""Development skill. The detached visual model never sees this file, tape, clock or state vector."""
from hashlib import sha256
from pathlib import Path
from time import monotonic, sleep
import numpy as np

ROLE, END, TEXTS = 'template', 0, ()
ROOT = Path(__file__).parent


def packet(obs):
    text = obs['instruction'].encode('utf8')
    fields = ('agentview_image', 'robot0_eye_in_hand_image', 'robot0_eef_pos',
              'robot0_eef_quat', 'robot0_gripper_qpos')
    return len(text).to_bytes(4, 'little') + text + b''.join(obs[n].tobytes() for n in fields)


def decide(j, blob):
    end = monotonic()+90
    box = ROOT/'spool'/str(j)
    box.mkdir()
    with (box/'input').open('xb') as f:
        f.write(blob)
    (box/'ready').touch(exist_ok=False)
    while not (box/'sent').exists():
        if monotonic() >= end or (box.parent/'STOP').exists():
            raise TimeoutError('missing decision')
        sleep(.005)
    message = (box/'reply').read_bytes()
    token = sha256(blob).digest()
    if message not in (token+b'H', token+b'L') or monotonic() >= end:
        raise ValueError('stale feedback')
    (box/'received').touch(exist_ok=False)
    high = message[-1:] == b'H'
    return high if ROLE == 'live' else not high


class Policy:
    def reset(self):
        self.t = 0
        self.tapes = np.fromfile(ROOT/'motor.bin', dtype='<f4').reshape(4, 280, 7)

    def predict(self, obs):
        j = TEXTS.index(obs['instruction'])
        t = self.t
        self.t += 10
        block = self.tapes[j, t:t+10].copy()
        if ROLE == 'skill' and t < END:
            return block
        if ROLE not in ('live', 'inverse'):
            raise ValueError('invalid role or skill overrun')
        if t == 100:
            self.first = packet(obs)
        if t < END:
            return None
        if t == END:
            self.hold = decide(j, self.first+packet(obs))
            block[:, :6] = 0
        if t < END+40:
            block[:, 6] = 1. if self.hold else -1.
        return block
