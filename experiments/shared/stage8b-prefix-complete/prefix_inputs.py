"""Read-only Stage 8B gates for the original, mixed, indexed cache (Linux)."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

# Positions in this particular mmap, NOT official task numbers. The two index
# pins, byte layout and digest of the positive list must match as a unit.
INDEX = {
    'task_idx.npy': '5ab541ffbfa45f7616af2a281e046baefdda61f5a24597faf817bf29f9bfca5c',
    'ep_end.npy': '791e0ce7ae7a01c37cd2f98674bd28bad85f16534c5508181b795f6d3d8a051f',
}
LABELS = '856a0539e03573219055acf7aefc554a5f9c8ea7c178574d5c0baea3968a202d'
BASE = '9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8'
COLLECTION = 'f9e5f99321a8491f807833eb7ac8714e6e84d34605d593f84f6c67eafcbb274a'
SKIP = {20: (1070, 57), 26: (1397, 59), 28: (1507, 57)}
DEV = (23, 24, 27)


def require(value, what):
    if not value:
        raise ValueError(what)


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def labels(f):
    """Use unbuffered I/O and seek past the three reserved records entirely."""
    require(f.read(2) == b'[\n', 'cache format')
    result = []
    for i in range(40):
        if i in SKIP:
            start, length = SKIP[i]
            require(f.tell() == start, 'label offset')
            f.seek(length, os.SEEK_CUR)
            result.append(None)
        else:
            end = next((s for s, _ in SKIP.values() if s > f.tell()), 2388)
            line = f.readline(end - f.tell())
            require(line.endswith(b'\n'), 'truncated label')
            result.append(json.loads(line.strip().rstrip(b',')))
    require(hashlib.sha256(json.dumps(result).encode()).hexdigest() == LABELS, '37 allowed labels')
    return [s or '' for s in result]


def allowed_indices(ids, ends, allow):
    require(ids.ndim == 1 and ids.shape == ends.shape and ids.size, 'index shape')
    starts = np.r_[0, np.flatnonzero(np.diff(ends)) + 1]
    require(np.array_equal(ends[starts], np.r_[starts[1:], len(ids)]), 'exclusive episode ends')
    require(not np.any((np.diff(ids) != 0) & (np.diff(ends) == 0)), 'task change inside episode')
    return np.flatnonzero(np.isin(ids, allow))


def checked_index(cache):
    for name, sha in INDEX.items():
        require(digest(cache / name) == sha, name)
    path = cache / 'tasks.json'
    require(path.stat().st_size == 2388, 'cache variant')
    with path.open('rb', buffering=0) as f:
        tasks = labels(f)
    ids, ends = (np.load(cache / n, allow_pickle=False) for n in INDEX)
    allow = [i for i, s in enumerate(tasks) if s]
    ix = allowed_indices(ids, ends, allow)
    require(len(allow) == 37 and len(ix) == 254877, 'clean frame budget')
    require(np.isin(ids[ix], DEV).sum() == 20692, 'dev frame budget')
    return tasks, ids, ends, ix


def payload_digest(cache, ix, n):
    # No whole-cache hash: the omitted rows must never be sampled, even in QA.
    bounds = np.split(ix, np.flatnonzero(np.diff(ix) != 1) + 1)
    result = {}
    for key, width in [('states', 8), ('actions', 7), ('image', None), ('image2', None)]:
        if width:
            arr = np.load(cache / (key + '.npy'), mmap_mode='r', allow_pickle=False)
            require(arr.shape == (n, width) and arr.dtype == np.float32, key)
        else:
            file = cache / (key + '.uint8.mmap')
            require(file.stat().st_size == n * 256 * 256 * 3, key)
            arr = np.memmap(file, dtype=np.uint8, mode='r', shape=(n, 256, 256, 3))
        h = hashlib.sha256()
        for span in bounds:
            data = arr[span[0]:span[-1] + 1]
            if width:
                require(np.isfinite(data).all(), key)
            h.update(data)
        result[key] = h.hexdigest()
        print(key, 'allowed payload checked', flush=True)
    return result


def main():
    parser = argparse.ArgumentParser()
    for key in ('cache', 'base', 'teachers', 'original', 'out'):
        parser.add_argument('--' + key, type=Path, required=True)
    a = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'stage8-smolvla-onmanifold-bootstrap'))
    from train_onmanifold_bootstrap import filter_dev_prefix_anchor_indices, validate_onmanifold_manifest
    from collect_onmanifold_rollouts import compute_action_manifold_stats

    tasks, ids, ends, ix = checked_index(a.cache)
    prefix, dev = filter_dev_prefix_anchor_indices(tasks, ids, ends, 37)
    starts = np.r_[0, np.flatnonzero(np.diff(ends)) + 1]
    starts = starts[np.isin(ids[starts], DEV)]
    expected = np.concatenate([np.arange(s, min(s + 37, ends[s])) for s in starts])
    require(tuple(dev) == DEV and len(starts) == 135 and len(prefix) == 4995, 'prefix budget')
    require(np.array_equal(prefix, expected) and np.isin(prefix, ix).all(), 'prefix membership')
    require(digest(a.base / 'model.safetensors') == BASE, 'base')
    source = a.original / 'bootstrap_collection_summary.json'
    require(digest(source) == COLLECTION, 'historical collection')
    pools = {}
    for name, pin in json.loads(source.read_bytes())['pools'].items():
        root = a.original / 'demos' / name
        m = root / 'manifest.json'
        require(digest(m) == pin['manifest_sha256'], name)
        teacher = a.teachers / pin['teacher_name'] / 'final' / 'model.safetensors'
        require(digest(teacher) == pin['teacher_weights_sha256'], 'teacher')
        doc = json.loads(m.read_bytes())
        validate_onmanifold_manifest(doc)
        require(doc['teacher_weights_sha256'] == pin['teacher_weights_sha256'], 'teacher binding')
        actions, files = [], {}
        for ep in doc['episodes']:
            p = root / ep['file']
            require(p.resolve().parent == root.resolve() and p.name not in files, 'episode path')
            files[p.name] = digest(p)
            n = ep['frames']
            with np.load(p, allow_pickle=False) as data:
                for k in ('image', 'image2'):
                    x = data[k]
                    require(x.shape == (n, 256, 256, 3) and x.dtype == np.uint8, k)
                for k, size in [('state', 8), ('action', 7)]:
                    x = data[k]
                    require(x.shape == (n, size) and x.dtype == np.float32 and np.isfinite(x).all(), k)
                actions.append(x)
        require(len(files) == 80 and compute_action_manifold_stats(actions) == pin['manifold_stats'], name)
        pools[name] = dict(episodes=len(files), frames=sum(map(len, actions)),
                           manifest_sha256=pin['manifest_sha256'], teacher_sha256=pin['teacher_weights_sha256'],
                           files_sha256=hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest())
        print(name, 'checked', flush=True)
    require(len(pools) == 2, 'pool count')
    report = dict(schema='stage8b-inputs-v1', base_sha256=BASE, collection_sha256=COLLECTION,
                  pools=pools, index_sha256=INDEX, allowed_labels_sha256=LABELS,
                  clean_tasks=37, clean_frames=len(ix), dev_frames=20692, dev_episodes=len(starts),
                  prefix_frames_per_episode=37, eligible_prefix_frames=len(prefix),
                  prefix_sha256=hashlib.sha256(prefix.astype('<i8').tobytes()).hexdigest(),
                  allowed_payload_sha256=payload_digest(a.cache, ix, len(ids)))
    with a.out.open('x', encoding='utf8') as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write('\n')


if __name__ == '__main__':
    main()
