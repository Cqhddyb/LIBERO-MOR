"""Synthetic adapter integration over the actual binary worker. Never launch a real model."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path.insert(0, str(SCRIPTS))
import vla_diag_pi0_fast_chunk as p
from vla_diag import Client
from vla_diag_fast_integrity import check, digest

TEXT = 'Put the two toys on the tray.'
SOURCE = r'''
import sys
from types import SimpleNamespace
sys.path.insert(0, {path!r})
import vla_diag_pi0_fast_chunk as p
import numpy as np
INTERFACE = p.INTERFACE = dict(p.INTERFACE, name='artificial', revision='no-model')
class Decoder:
    _paligemma_tokenizer = SimpleNamespace(decode=str)
    _fast_tokenizer = SimpleNamespace(bpe_tokenizer=SimpleNamespace(decode=lambda _: 'a'*70))
    def extract_actions(self, text, h, w):
        if 'Action: ' in self._paligemma_tokenizer.decode(text):
            self._fast_tokenizer.bpe_tokenizer.decode(text)
            return np.full((h,w), .125, np.float32)
        return np.zeros((h,w), np.float32)
audit = p.integrity.ObservedDecoder(Decoder())
class Model:
    def infer(self, data):
        i = self._rng - 60500
        a, b = data['observation/image'], data['observation/wrist_image']
        p.check(data['prompt'] == {text!r} and a[0,0].tolist() == [21,i,3] and b[0,0].tolist() == [31,i,4]
                and not a[-1,-1].any() and not b[-1,-1].any() and a.flags.c_contiguous and b.flags.c_contiguous,
                'vision or language drift')
        expected = np.array([.5, i/64, .25, 0., 0., np.pi, .02, -.02], dtype=np.float32)
        p.check(data['observation/state'].tobytes() == expected.tobytes(), 'state drift')
        normalized = audit.extract_actions('missing' if i == 7 else 'Action: x', 10, 7)
        out = normalized.copy()
        out[:,0] = np.arange(10)/16
        out[:,1] = i/64
        out[:,2] = [1.25, -1.25]*5
        out[:,6] = [0., -0., .125, -.0625, .5]*2
        self._rng += 1
        return dict(actions=out)
p.load = lambda: (Model(), int, audit)
Policy = p.Policy
'''


def frame(i, role):
    a, b = np.zeros((2, 256, 256, 3), np.uint8)
    a[-1,-1], b[-1,-1] = [21, i, 3], [31, i, 4]
    return dict(instruction=TEXT, agentview_image=a, robot0_eye_in_hand_image=b,
                robot0_eef_pos=np.array([.5, i/64, .25], np.float32),
                robot0_eef_quat=np.array([0., 0., 1., 0.], np.float32),
                robot0_gripper_qpos=np.array([.02, -.02], np.float32),
                oracle=i, simulator_state=role, task_id=role)


def public(obs):
    return {k: obs[k] for k in ['instruction', *p.PROP, p.FRONT, p.WRIST]}


def expected():
    t = np.arange(560)
    a = np.full((560, 7), .125, np.float32)
    a[70:80] = 0
    a[:,0] = (t % 10)/16
    a[:,1] = (t // 10)/64
    a[:,2] = np.where(t%2 == 0, 1, -1)
    a[:,6] = np.tile(np.array([0., -0., .125, -.0625, .5], np.float32), 112)
    return a


def stream(client, role):
    client.reset()
    check(not client.queue, 'reset did not drain queue')
    packets, tape = [], []
    ask = client.exchange

    def verify(data):
        raw, pixels = data.split(b'\n', 1)
        state = dict(instruction=TEXT, **{k: obs[k].tolist() for k in p.PROP})
        check(json.loads(raw) == dict(op='predict', state=state, views=[p.FRONT, p.WRIST])
              and pixels == obs[p.FRONT].tobytes() + obs[p.WRIST].tobytes(), 'different packet')
        packets.append(sha256(data).hexdigest())
        return ask(data)

    client.exchange = verify
    try:
        for i in range(56):
            obs = frame(i, role)
            for tick in range(10):
                reply = client.infer_step(obs)
                check(reply['replan_called'] is (tick == 0), 'ten-tick cadence changed')
                tape.append(reply['action'])
    finally:
        client.exchange = ask
    check(len(packets) == len(set(packets)) == 56 and not client.queue, 'unexpected calls')
    actual = np.stack(tape)
    check(actual.tobytes() == expected().tobytes(), 'changed actuator bytes')
    return dict(packets=p.files.digest(packets), commands=digest(actual))


def verify_journal(records):
    check(len(records) == 227 and records[0] == dict(interface=dict(p.INTERFACE, name='artificial', revision='no-model')),
          'incomplete or non-fixture log')
    target = expected()
    for episode in range(2):
        start = 1 + episode*113
        check(records[start] == dict(reset=episode, seed=60500), 'reset boundary')
        for i in range(56):
            attempt, receipt = records[start+1+2*i:start+3+2*i]
            obs = p.observation(public(frame(i, 'unused')))
            key = dict(episode=episode, index=i, input=p.fingerprint(obs))
            check(attempt == dict(attempt=key) and receipt['receipt'] == key, 'unmatched reply')
            event = receipt['event']
            sent = target[10*i:10*i+10]
            native = sent.copy()
            native[:, 2] *= 1.25
            check(event['sent_sha256'] == digest(sent) and event['native_sha256'] == digest(native)
                  and event['channels_clipped'] == [0, 0, 10, 0, 0, 0, 0] and event['ticks_clipped'] == 10
                  and event['status'] == ('missing_header' if i == 7 else 'decoded')
                  and event['coefficients'] == (None if i == 7 else 70) and event['normalized_zero'] is (i == 7),
                  'unexpected branch or clip')
    return dict(Counter(row['event']['status'] for row in records if 'event' in row))


def run():
    p.verify_code()
    with TemporaryDirectory() as tmp:
        fixture = Path(tmp)/'fixture.py'
        audit = Path(tmp)/'audit'
        fixture.write_text(SOURCE.format(path=str(SCRIPTS), text=TEXT), encoding='utf8')
        env = dict(os.environ, CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', VLA_FAST_AUDIT=str(audit))
        with subprocess.Popen([sys.executable, '-B', '-I', str(SCRIPTS/'vla_diag_worker.py'), str(fixture)],
                              cwd=tmp, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                client = Client(proc, fixture)
                result = stream(client, 'direct')
                check(stream(client, 'delegated') == result, 'privileged field leaked')
                proc.stdin.close()
                check(proc.wait(20) == 0, 'worker failed')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
        rows = [json.loads(s) for s in audit.read_bytes().splitlines()]
        totals = verify_journal(rows)
        return dict(kind='synthetic-worker', roles=['direct', 'delegated'], ticks_each=560,
                    calls_each=56, audit=p.files.digest(rows), statuses=totals, real_policy_calls=0,
                    score=None, physical_trials=0, **result)


if __name__ == '__main__':
    check(sys.argv[1:] in ([], ['--save']), 'unexpected flag')
    result = run()
    path = HERE/'transport.json'
    if sys.argv[1:]:
        with path.open('xb') as f:
            f.write((json.dumps(result, indent=2, sort_keys=True) + '\n').encode())
    check(json.loads(path.read_bytes()) == result, 'different transport')
    print(result)
