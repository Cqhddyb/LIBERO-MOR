"""Run both host roles through the public worker with a synthetic signed-action policy."""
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
sys.path[:0] = [str(SCRIPTS), str(HERE)]
import vla_diag_pi05_chunk as p
from vla_diag import Client

TEXT = 'Move the toy to the tray.'
FIXTURE = '''
import sys
sys.path.insert(0, {folder!r})
import vla_diag_pi05_chunk as p
import numpy as np
INTERFACE = dict(p.INTERFACE, name='dual-view-fixture', revision='synthetic-no-weights')
class Model:
    def infer(self, x):
        i = self._rng - 60500
        p.need(x['prompt'] == {text!r} and x['observation/image'][0,0].tolist() == [21, i, 3] and
               x['observation/wrist_image'][0,0].tolist() == [31, i, 4] and
               x['observation/state'].tobytes() == bytes(32), 'input drift')
        a = np.zeros((10, 7), np.float32)
        a[:, 0] = np.arange(10)/16
        a[:, 1] = i/128
        a[:, 2] = [-1.25, 1.25]*5
        a[:, 6] = [0.125, -0.0625, 0., -0., 0.5]*2
        self._rng += 1
        return dict(actions=a)
class Tools:
    @staticmethod
    def resize_with_pad(x, h, w):
        return x[:h,:w]
p.load = lambda: (Model(), Tools, int)
Policy = p.Policy
'''


def frame(i, role):
    a, b = np.zeros((2, 256, 256, 3), np.uint8)
    a[-1,-1], b[-1,-1] = [21, i, 3], [31, i, 4]
    return dict(instruction=TEXT, agentview_image=a, robot0_eye_in_hand_image=b, policy_role=role,
                robot0_eef_pos=[0., 0., len(role)], task_id=role, goal=role, oracle=not bool(i))


def reference():
    t = np.arange(560)
    data = np.zeros((560,7), np.float32)
    data[:,0] = (t % 5)/16
    data[:,1] = (t // 5)/128
    data[:,2] = np.where(t % 5 % 2 == 0, -1, 1)
    data[:,6] = np.tile(np.array([1/8, -1/16, 0., -0., .5], np.float32), 112)
    return data.astype('<f4', copy=False).tobytes()


def exercise(client, role):
    client.reset()
    p.need(not client.queue, 'residual commands')
    calls, tape = [], []
    header = json.dumps(dict(op='predict',state=dict(instruction=TEXT),views=[p.FRONT,p.WRIST])).encode()+b'\n'
    original = client.exchange

    def checked(packet):
        p.need(packet == header + obs[p.FRONT].tobytes() + obs[p.WRIST].tobytes(), 'wire corruption')
        calls.append(sha256(packet).hexdigest())
        return original(packet)

    client.exchange = checked
    try:
        for i in range(112):
            obs = frame(i, role)
            for j in range(5):
                reply = client.infer_step(obs)
                p.need(reply['replan_called'] == (j == 0), 'cadence')
                tape.append(reply['action'].copy())
    finally:
        client.exchange = original
    p.need(len(calls) == len(set(calls)) == 112 and not client.queue, 'incomplete allocation')
    raw = np.stack(tape).astype('<f4', copy=False).tobytes()
    p.need(raw == reference(), 'action transport drift')
    return dict(packet_chain=p.digest(calls), command_stream=sha256(raw).hexdigest())


def run():
    with tempfile.TemporaryDirectory() as folder:
        adapter = Path(folder)/'fixture.py'
        adapter.write_text(FIXTURE.format(folder=str(SCRIPTS),text=TEXT),encoding='utf8')
        env = dict(os.environ, CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1')
        with subprocess.Popen([sys.executable,'-B','-I',str(SCRIPTS/'vla_diag_worker.py'),str(adapter)],
                              env=env,cwd=folder,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                client = Client(proc,adapter)
                a = exercise(client,'direct')
                # Interrupt a partial grant and check that reset discards all pending actions.
                client.reset()
                client.infer_step(frame(0,'discard'))
                p.need(len(client.queue) == 4,'preemption fixture')
                b = exercise(client,'delegated')
                p.need(a == b, 'different route')
                proc.stdin.close()
                p.need(proc.wait(timeout=20) == 0, 'worker exit')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    return dict(kind='synthetic-dual-view-wire', roles=['direct','delegated'], blocks_each=112, ticks_each=560,
                interrupted_queries=1, discarded_after_reset=4, physical_ticks=0, real_policy_calls=0, score=None, **a)


if __name__ == '__main__':
    p.need(sys.argv[1:] in ([], ['--freeze']), 'unexpected flags')
    result = run()
    path = HERE/'transport.json'
    if sys.argv[1:]:
        path.open('x',encoding='utf8',newline='\n').write(json.dumps(result,sort_keys=True,indent=2)+'\n')
    p.need(result == json.loads(path.read_bytes()), 'different receipt')
    print(p.digest(result))
