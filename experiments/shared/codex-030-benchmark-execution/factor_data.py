"""Private, matched, verified inputs for the dev-only 2 x 2. No simulator imports."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from dev_corpus import HORIZON, assignments, digest_file, directory, summarize
from dev_home import require
from factor_spec import CHUNK, padding, request


class Dataset:
    def __init__(self, root, report, condition, pin):
        require(digest_file(report) == pin, 'Data report changed')
        doc = json.loads(report.read_bytes())
        require(doc['summary'] == summarize(doc['rows']), 'Invalid verification summary')
        rows = {tuple(r['key']): r for r in doc['rows']}
        self.keys = assignments(condition)
        self.samples = []
        for key in self.keys:  # open only the 120 trajectories allocated to this condition
            path = root / directory(key)
            require(not path.is_symlink() and path.parent.resolve() == root.resolve(), 'Episode directory')
            arrays = []
            for name, shape, dtype in [('images', (2, 3, 256, 256), np.uint8), ('state', (8,), np.float32),
                                       ('action', (7,), np.float64)]:
                f = path / (name + '.npy')
                require(digest_file(f) == rows[key]['files'][name], 'Changed demonstration file')
                arr = np.load(f, allow_pickle=False, mmap_mode='r')
                require(arr.shape == (HORIZON, *shape) and arr.dtype == dtype, 'Episode format')
                arrays.append(arr)
            self.samples.append((*arrays, request(key)))

    def batch(self, indices, pre):
        import torch
        views, poses, actions, masks, tasks = [], [], [], [], []
        for j, t in indices:
            require(type(j) is int and 0 <= j < len(self.samples), 'Sample index')
            frames, state, act, task = self.samples[j]
            n_pad = padding(t)
            views.append(frames[t])
            poses.append(state[t])
            ii = np.minimum(np.arange(t, t+CHUNK), HORIZON-1)
            actions.append(act[ii])
            masks.append(np.arange(CHUNK) >= CHUNK-n_pad)
            tasks.append(task)
        imgs = torch.from_numpy(np.stack(views)).float().div_(255.)
        raw = {'observation.images.image': imgs[:,0], 'observation.images.image2': imgs[:,1],
               'observation.state': torch.from_numpy(np.stack(poses)), 'task': tasks,
               'action': torch.from_numpy(np.stack(actions)).float()}
        out = pre(raw)
        out['actions_id_pad'] = torch.from_numpy(np.stack(masks)).to('cuda:0')
        require(out['action'].shape == (len(indices), CHUNK, 7), 'Action prep')
        return out


def tensor_id(x):
    return sha256(x.detach().cpu().contiguous().numpy().tobytes()).hexdigest()


def write(path: Path, record):
    with path.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(record, f, sort_keys=True, allow_nan=False, separators=(',', ':'))
        f.write('\n')
