"""Offline exercise of the real process wire with a numerical fixture, not a learned model."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path[:0] = [str(HERE), str(SCRIPTS)]
import cogact_external as policy
from vla_diag import Client, encode, contract
from vla_diag_rua_skill_wire import FrontSkillWire, compare_matched

TEXT = 'Move the toy to the tray'
# An asymmetric RGB frame and non-binary signed values make rotation and sign errors visible.
FIXTURE = '''
import sys
from pathlib import Path
sys.path.insert(0, str(Path({folder!r})))
import cogact_external as cog
import numpy as np
INTERFACE = dict(cog.INTERFACE, name='synthetic-front-only', revision='fixture-no-weights')
class Policy:
    def reset(self):
        self.idx = 0
    def predict(self, obs):
        text, image = cog.observation(obs)
        if text != {text!r} or image[0,0].tolist() != [0, 0, 39] or image[-1,-1].tolist() != [2, self.idx, 0]:
            raise ValueError('input or reset drift')
        self.idx += 1
        a = np.zeros((16, 7), dtype=np.float32)
        a[:, 0] = np.arange(16) / 16
        a[:, 1] = self.idx / 64
        a[:, 6] = [0.125, -0.0625, 0., -0.] * 4
        return cog.commands(a)
'''


def frame(i):
    im = np.zeros((256, 256, 3), dtype=np.uint8)
    im[0, 0], im[-1, -1] = [2, i, 0], [0, 0, 39]
    return im


def channel(i, role):
    # These deliberately differ. None of them, except the raw front view and text, may cross.
    return dict(instruction=TEXT, agentview_image=frame(i), role=role, grant=role+str(i),
                robot0_eye_in_hand_image=np.full((256, 256, 3), role == 'direct', np.uint8),
                robot0_eef_pos=[1, 2, len(role)], robot0_eef_quat=[0, 0, 0, 1], robot0_gripper_qpos=[0, 0],
                privileged='not for the worker', task_id='not for the worker')


def series(client, role):
    client.reset()
    first = sha256(frame(0).tobytes()).hexdigest()
    audit = FrontSkillWire(TEXT, first, horizon=16, ticks=560)
    applied = []
    for i in range(35):
        obs = channel(i, role)
        packet = encode(obs, client.spec)
        audit.send(packet, obs[policy.CAM])
        reply = client.exchange(packet)
        chunk = np.array(reply['chunk'], dtype=np.float32)
        audit.receive(chunk)
        client.queue.extend(chunk)
        for _ in range(16):
            applied.append(client.queue.popleft().copy())
    tape = np.stack(applied)
    if tape[:, 6].tobytes() != np.tile(np.array([0.125, -0.0625, 0., -0.], dtype=np.float32), 140).tobytes():
        raise ValueError('gripper corrupted')
    return audit.finish(tape)


def run():
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder)/'fixture.py'
        file.write_text(FIXTURE.format(folder=str(HERE), text=TEXT), encoding='utf8')
        env = dict(os.environ, CUDA_VISIBLE_DEVICES='', PYTHONDONTWRITEBYTECODE='1', HF_HUB_OFFLINE='1')
        with subprocess.Popen([sys.executable, '-B', '-I', str(SCRIPTS/'vla_diag_worker.py'), str(file)],
                              cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as proc:
            try:
                client = Client(proc, file)
                expected = contract(dict(policy.INTERFACE, name='synthetic-front-only'))
                if client.spec != expected:
                    raise ValueError('unexpected fixture')
                direct = series(client, 'direct')
                client.queue.append(np.ones(7, np.float32))  # must not survive the next reset
                delegated = series(client, 'delegated')
                client.proc.stdin.close()
                if proc.wait(timeout=30):
                    raise RuntimeError('failed fixture worker')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    match = compare_matched(direct, delegated)
    if not match['same_actions_given_equal_inputs']:
        raise ValueError('role-dependent response')
    return dict(kind='synthetic-transport-only', actual_model_calls=0, simulated_ticks=0,
                policy_episodes=0, score=None, fixture_calls_per_role=35, commands_per_role=560,
                first_view=direct['wire_views'], inputs=policy.pin(direct['packets']),
                commands=direct['actions'], comparison=match)


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['--freeze']):
        raise ValueError('unknown option')
    raw = (json.dumps(run(), indent=2, sort_keys=True) + '\n').encode()
    path = HERE/'transport.json'
    if sys.argv[1:]:
        path.open('xb').write(raw)
    if path.read_bytes().replace(b'\r\n', b'\n') != raw:
        raise ValueError('different result')
    print(sha256(raw).hexdigest())
