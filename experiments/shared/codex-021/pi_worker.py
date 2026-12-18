"""018 model in its own interpreter. No simulator import, ground truth or done signal."""
import hashlib
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import tarfile
from types import SimpleNamespace

import numpy as np

IMAGES = ('agentview_image', 'robot0_eye_in_hand_image')
STATE = ('robot0_eef_pos', 'robot0_eef_quat', 'robot0_gripper_qpos')
WEIGHTS = '39d8bd0eb7d4aa4ce9e6642bb28ef9cd966437aabd5a4d2897ca19a73287e573'
NORM = 'b3a44bb2810436fb62917decaea58bd4d9110255df527dea21e8fd40c960bd84'
SOURCE = '01abd0766486589d133dc2662530346d4e29adbef8e9a26c8bd29f3a2627c9e0'
TOKENIZER = '8986bb4f423f07f8c7f70d0dbe3526fb2316056c17bae71b1ea975e77a168fc6'


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def send(io, data):
    io.write(json.dumps(data, allow_nan=False).encode() + b'\n')
    io.flush()


class Pi:
    def __init__(self):
        left, right = socket.socketpair()
        env = dict(os.environ, PYTHONPATH=os.environ['PI_MODULES'])
        with left, right:
            left.settimeout(300)
            self.proc = subprocess.Popen([env['PI_PYTHON'], __file__, str(right.fileno())],
                                         pass_fds=(right.fileno(),), env=env)
            self.io = left.makefile('rwb')
        self.info = json.loads(self.io.readline())

    def reset(self, seed):
        send(self.io, dict(seed=seed))
        before, after = json.loads(self.io.readline())
        assert after == 0
        return before

    def step(self, obs, instruction):
        send(self.io, dict(language=instruction, state=[obs[k].tolist() for k in STATE]))
        for k in IMAGES:
            self.io.write(obs[k].tobytes())
        self.io.flush()
        action, size, chunk = json.loads(self.io.readline())
        return np.asarray(action, dtype=np.float32), size, chunk

    def close(self):
        self.io.close()
        assert self.proc.wait(timeout=60) == 0


def worker(io):
    import torch
    from vla_diag_layer3 import adapters_extra as adapter

    gate = json.loads(Path(os.environ['PI_GATE']).read_bytes())
    root = Path(os.environ['PI_ASSETS'])
    ckpt = root / 'pi05_libero_official_torch'
    src = root / 'openpi-215abfb'
    archive = root / 'openpi-215abfb.tar.gz'
    assert gate['pass'] and gate['upstream_commit'] == '215abfb'
    assert sha(archive) == SOURCE
    with tarfile.open(archive) as bundle:
        for member in bundle:
            if member.isfile() and member.name.endswith('.py'):
                assert (src/member.name).read_bytes() == bundle.extractfile(member).read(), member.name
    assert sha(Path(os.environ['OPENPI_DATA_HOME'])/'big_vision/paligemma_tokenizer.model') == TOKENIZER
    assert sha(ckpt/'config.json') == gate['checkpoint_config_sha256']
    assert sha(ckpt/'assets/physical-intelligence/libero/norm_stats.json') == NORM
    assert sha(ckpt/'model.safetensors') == WEIGHTS
    assert torch.__version__ == gate['torch_version'] and torch.cuda.device_count() == 1
    assert torch.cuda.get_device_name().endswith(('RTX 4090','RTX 5090','RTX 5090 D'))
    if torch.cuda.get_device_name().endswith('5090 D'):
        assert gate['gpu_name'] == torch.cuda.get_device_name() and all(gate['gates'].values())
    policy = adapter.Pi05TorchProbePolicy(ckpt, openpi_src=src, device='cuda:0', num_steps=10,
                                         discrete_state_input=False, replan_horizon=5)
    assert not policy.model.training and next(policy.model.parameters()).is_cuda
    assert any(p.dtype == torch.bfloat16 for p in policy.model.parameters())
    assert not policy.last_diagnostics['discrete_state_input'] and policy.replan_horizon == 5
    send(io, dict(checkpoint=gate['checkpoint_public_id'], config=gate['checkpoint_config_sha256'],
                  openpi='215abfb', weights=WEIGHTS, norm=NORM, tokenizer=TOKENIZER, source=SOURCE,
                  adapter=sha(Path(adapter.__file__)), gpu=torch.cuda.get_device_name(), torch=torch.__version__,
                  native=[10,7], horizon=5, discrete_state_input=False, precision='bfloat16', num_steps=10))

    raw_infer = policy._policy.infer
    chunks = []

    def audited(inputs):
        output = raw_infer(inputs)
        raw = np.asarray(output['actions'], dtype=np.float32)
        assert raw.shape == (10, 7) and np.isfinite(raw).all()
        chunks.append(raw.copy())
        return output

    policy._policy.infer = audited
    queue = policy._chunk_queue
    while line := io.readline():
        msg = json.loads(line)
        if 'seed' in msg:
            before = len(queue)
            policy.reset()
            random.seed(msg['seed'])
            np.random.seed(msg['seed'])
            torch.manual_seed(msg['seed'])
            send(io, [before, len(queue)])
            continue
        state = {k: np.asarray(v) for k,v in zip(STATE, msg['state'], strict=True)}
        images = {k: np.frombuffer(io.read(256*256*3), np.uint8).reshape(256,256,3) for k in IMAGES}
        obs = SimpleNamespace(images=images, proprioception=state, language=msg['language'], raw=None)
        new = not queue
        action = policy.predict(obs)
        assert len(chunks) == int(new) and torch.cuda.max_memory_allocated() <= 30.5 * 2**30
        send(io, [action.tolist(), len(queue), chunks.pop().tolist() if new else None])
    policy.close()


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    with socket.socket(fileno=int(sys.argv[1])) as sock, sock.makefile('rwb') as stream:
        worker(stream)
