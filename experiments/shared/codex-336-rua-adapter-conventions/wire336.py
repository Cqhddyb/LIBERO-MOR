"""A paired, model-free counterexample using the real open-control wire codec in memory."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent/'codex-333-rua-open-control')]
import probe336 as probe
import open_pipes333 as bridge
from open_pipes333 import oc, wire, require


def transaction(k):
    text, front, wrist, state = probe.fixture(k)
    raw = dict(agentview_image=front, robot0_eye_in_hand_image=wrist,
               robot0_eef_pos=state[:3], robot0_eef_quat=state[3:7], robot0_gripper_qpos=state[7:])
    packet = oc.observe(text, raw)
    nonce = sha256(f'synthetic-{k}'.encode()).digest()[:16]
    request = bridge.request(packet, nonce)
    return packet, nonce, request


def observations():
    """Canonical synthetic inputs, produced by the existing host and worker implementations."""
    for k in range(3):
        packet, nonce, request = transaction(k)
        stream = BytesIO(request)
        echo, observation = wire.receive(stream)
        require(nonce == echo and packet.digest() == observation.digest().hex() and not stream.read(),
                'unexpected synthetic request')
        yield observation


def permute_read(obs):
    text, f, w, state = probe.reading(obs)
    out = state.copy()
    out[:2] = state[[1, 0]]
    return text, f, w, out


def permute_write(block):
    out = block.copy()
    out[:, :2] = block[:, [1, 0]]
    return out


def reply(role, k, read, write):
    packet, nonce, request = transaction(k)
    def echo(obs):
        state = read(obs)[3]
        block = np.zeros((10, 7), dtype=np.float32)
        block[:, :3] = state[:3]
        answer = write(block)
        return (k == 0, answer) if role == 'upper' else answer
    outgoing = BytesIO()
    wire.serve(role, echo, incoming=BytesIO(request), outgoing=outgoing)
    raw = outgoing.getvalue()
    decoded = bridge.decode(raw, role, nonce, packet)
    require(decoded[0] == packet.digest() and decoded[-1].dtype == np.float32, 'wrong reply binding')
    if role == 'upper':
        require(decoded[1] == (k == 0), 'wrong delegation bit')
    return raw


def audit():
    result = {}
    for role in ('upper', 'skill'):
        reference = [reply(role, k, probe.reading, probe.writing) for k in range(3)]
        cases = {}
        for i, read in enumerate((probe.reading, permute_read)):
            for j, write in enumerate((probe.writing, permute_write)):
                report = probe.check(observations(), read=read, write=write)
                variants = reference if i == j == 0 else [reply(role, k, read, write) for k in range(3)]
                equal = sum(x == y for x, y in zip(reference, variants, strict=True))
                require(equal == (3 if i == j else 0) and report['read_exact'] == (i == 0)
                        and report['write_exact'] == (j == 0), 'cancellation check failed')
                cases[f'{i}{j}'] = dict(matches=equal, total=3, status=report['status'],
                                        input_exact=report['read_exact'], command_exact=report['write_exact'],
                                        reply_digests=[sha256(x).hexdigest() for x in variants])
        result[role] = cases
    return dict(schema='rua-xy-cancellation-v1', roles=result, measured_replies=24, task_score=None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--verify', type=Path)
    args = cli.parse_args()
    row = audit()
    if args.verify:
        require(oc.encode(json.loads(args.verify.read_bytes())) == oc.encode(row), 'different demonstration')
    print(json.dumps(row, allow_nan=False, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
