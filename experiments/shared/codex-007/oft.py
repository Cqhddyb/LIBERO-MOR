"""Isolate OFT's NumPy/TF stack. A local inherited socket carries only permitted observations."""
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import numpy as np

IMAGES = ('agentview_image', 'robot0_eye_in_hand_image')
PROPRIO = ('robot0_eef_pos', 'robot0_eef_quat', 'robot0_gripper_qpos')
FILES = {
    'model-00001-of-00004.safetensors': '8b30a7951e68703e1731957190d9f1d6e1eaa82f05b53909608eb0510875b11d',
    'model-00002-of-00004.safetensors': 'af4773166950ddda1da6b3c5367796a52e7d5e7216f97041d9ad0721a25e53fe',
    'model-00003-of-00004.safetensors': '5a62791dd46ec4a85b353920aa07eff3582ceb5e9b6b853ad0f38de36fcab75d',
    'model-00004-of-00004.safetensors': 'a877e3fece1feafb80f59f91585ce04379ee39e2bf9a25cb7b4acf237e896e60',
    'action_head--300000_checkpoint.pt': 'f9647226ca9a1ee64ff8ed1ec380c89110afc6fc2bf6d0ae463cc4023165b4dc',
    'proprio_projector--300000_checkpoint.pt': '1792c6e19381d3c7c814e2d49836a855d3a38b0693919416f52b3c5af39505c8',
    'config.json': 'edd5c5cf6d7927e07465cf086ebe41f7b3ec8f3b128a51f71d6db14dad7ad8b1',
    'dataset_statistics.json': '6ec6ef68d0d5bae4cb5f9fc9acb715a22b9f4545e9e9b300d0d88695cd7afec3',
}


def send(stream, record):
    stream.write(json.dumps(record, allow_nan=False).encode() + b'\n')
    stream.flush()


class OFT:
    def __init__(self):
        parent, child = socket.socketpair()
        env = dict(os.environ, PYTHONPATH=os.environ['OFT_PYTHONPATH'])
        with child:
            self.proc = subprocess.Popen([env['OFT_PYTHON'], __file__, str(child.fileno())],
                                         pass_fds=(child.fileno(),), env=env)
        self.io = parent.makefile('rwb')
        parent.close()
        self.info = json.loads(self.io.readline())

    def reset(self, seed):
        send(self.io, {'seed': seed})

    def predict(self, obs):
        send(self.io, {'language': obs.language, 'state': [obs.proprioception[k].tolist() for k in PROPRIO]})
        for key in IMAGES:
            self.io.write(obs.images[key].tobytes())
        self.io.flush()
        action, self.last_diagnostics = json.loads(self.io.readline())
        return action

    def close(self):
        self.io.close()
        assert self.proc.wait(timeout=60) == 0


def worker(io):
    import random
    from importlib.metadata import version
    import torch
    from libero.libero.benchmark.vla_adapters import OpenVLAOFTAdapter, make_vla_observation
    root = Path(os.environ['OFT_DIR'])
    ckpt = root / 'openvla-7b-oft-finetuned-libero-spatial-object-goal-10'
    for path, expected in FILES.items():
        sha = hashlib.sha256()
        with (ckpt / path).open('rb') as f:
            for block in iter(lambda: f.read(8 << 20), b''):
                sha.update(block)
        assert sha.hexdigest() == expected, path
    policy = OpenVLAOFTAdapter(str(ckpt), repo_path=str(root / 'openvla-oft'), suite='libero_object', device='cuda:0')
    assert policy.unnorm_key in ('libero_object', 'libero_object_no_noops')
    assert next(policy.model.parameters()).is_cuda and policy.num_open_loop_steps == 8
    send(io, dict(norm=policy.unnorm_key, torch=version('torch'), transformers=version('transformers'),
                  numpy=version('numpy'), gpu=torch.cuda.get_device_name(), files=FILES))
    while line := io.readline():
        item = json.loads(line)
        if 'seed' in item:
            seed = item['seed']
            random.seed(seed)
            np.random.seed(seed)
            torch.manual_seed(seed)
            policy.reset()
            continue
        data = {k: np.asarray(x) for k, x in zip(PROPRIO, item['state'], strict=True)}
        for key in IMAGES:
            data[key] = np.frombuffer(io.read(256*256*3), np.uint8).reshape(256, 256, 3).copy()
        act = policy.predict(make_vla_observation(data, item['language']))
        send(io, [act.tolist(), policy.last_diagnostics])


if __name__ == '__main__':
    with socket.socket(fileno=int(sys.argv[1])) as sock, sock.makefile('rwb') as stream:
        worker(stream)
