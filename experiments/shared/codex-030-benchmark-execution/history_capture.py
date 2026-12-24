"""08d1: re-render only the eight previously measured 08b3 grip trajectories.

Private history files stay on the evaluating node. This program does not call a policy.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil

import numpy as np

from rule_controls import HERE, PINS, prior
from vla_diag_route import canonical, grid, require, sha
from routing import camera_pair

STEPS = (68, 69, 70)


def sources():
    sites = {k: s for k, s in grid().items() if s['case'] in ('clean', 'slip')}
    require(len(sites) == 8 and all(s['t'] == STEPS[-1] and s['idx'] in (3, 4) and s['init'] in (3, 4)
                                    and s['ep']['suite'] == 'libero_goal' for s in sites.values()), 'Wrong sites')
    ledgers = {}
    for size in PINS:
        prior(size)  # complete 08b3 card, old requests and pinned revisions
        pairs = json.loads((HERE/f'route_{size}.json').read_bytes())['pairs']
        ledgers[size] = {k: pairs[k]['online'] for k in sites}
    for k, ref in ledgers['2b'].items():
        require(all(ref[a] == ledgers['8b'][k][a] for a in ('raw_prefix', 'prefix', 'rgb', 'spot', 'handover')),
                'Source prefix disagreement')
    return sites, ledgers['2b']


def attest_graphics(lines, pid):
    seen = []
    for line in lines.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        gpu, proc, kind, *_ = line.split()
        if proc.isdigit() and (int(gpu) == 0 or int(proc) == pid):
            seen.append((int(gpu), int(proc), kind))
    require(seen == [(0, pid, 'G')], 'Unexpected rendering device or occupancy')


@contextmanager
def renderer():
    import fcntl
    from route_split import physical, idle, smi
    require(__debug__, 'Assertions required')
    fd = os.open(f'/tmp/vla-diag-{os.getuid()}-gpu0.lock', os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        idle(0)
        require(smi('-i', '0', '--query-gpu=name,driver_version', '--format=csv,noheader') ==
                'NVIDIA GeForce RTX 5090, 595.58.03', 'Device changed')
        os.environ.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES='0', MUJOCO_GL='egl',
                          PYOPENGL_PLATFORM='egl', __GL_THREADED_OPTIMIZATIONS='0')
        egl = physical.resolve_egl_device(0)
        os.environ.update(CUDA_VISIBLE_DEVICES='', MUJOCO_EGL_DEVICE_ID=str(egl))
        idle(0)
        yield egl
    finally:
        os.close(fd)


def check_replay(ref, row, gpu, cpu, checks, frames, original):
    require(canonical(row) == canonical(gpu) == canonical(cpu), 'Private physics disagreement')
    require(all(checks[k] == ref[k] for k in ('raw', 'raw_prefix', 'prefix')) and
            all(row[k] == ref[k] for k in ('handover', 'terminal', 'executed', 'trace_sha', 'spot')),
            'Trace or checkpoint disagreement')
    require(set(row['scores']) == set(ref['scores']) and
            all(row['scores'][t][k] == v for t, score in ref['scores'].items() for k, v in score.items()) and
            all(row['events'][k] == v for k, v in ref['events'].items()), 'Published score mismatch')
    require(list(frames) == list(STEPS) and all(x.shape == (2, 256, 256, 3) and x.dtype == np.uint8
            for x in frames.values()), 'Time or camera mismatch')
    require(original.dtype == np.uint8 and np.array_equal(frames[70], original)
            and sha(original.tobytes()) == ref['rgb'], 'Decision frame mismatch')
    return np.stack(list(frames.values()))


def capture(root, out):
    from route_split import physical, smi
    require(not out.exists() and shutil.disk_usage(out.parent).free >= 100*(1 << 30), 'Output or space')
    sites, refs = sources()
    require(sha((root/'ledger.json').read_bytes()) == PINS['2b'], 'Wrong source ledger')
    out.mkdir(mode=0o700)
    receipts = {}
    with renderer() as egl:
        assets = {idx: physical.assets(idx) for idx in (3, 4)}
        for key, site in sorted(sites.items()):
            dest = root/key/'online'
            path, states = assets[site['idx']]
            with np.load(dest/'actions.npz', allow_pickle=False) as archive:
                raw, executed = archive['raw'], archive['executed']
            gpu, cpu = (json.loads((dest/f'{name}.json').read_bytes()) for name in ('gpu', 'cpu'))
            checks = physical.check_actions(site, gpu, raw, executed)
            frames = {}

            def playback(obs):
                k = obs['steps']
                if k == 0:
                    attest_graphics(smi('pmon', '-c', '1', '-s', 'm'), os.getpid())
                if k in STEPS:
                    require(k not in frames, 'Repeated tick')
                    frames[k] = np.stack(camera_pair(obs['agentview_image'], obs['robot0_eye_in_hand_image']))
                return raw[k].copy()

            row, a, b = physical.measure(path, states[site['init']], site, playback, egl)
            require(a.tobytes() == raw.tobytes() and b.tobytes() == executed.tobytes(), 'Replay action drift')
            original = np.load(dest/'rgb.npy', allow_pickle=False)
            stack = check_replay(refs[key], row, gpu, cpu, checks, frames, original)
            with (out/f'{key}.npy').open('xb') as f:
                np.save(f, stack, allow_pickle=False)
            receipts[key] = sha(stack.tobytes())
            print('MATCHED', key, receipts[key], flush=True)
    with (out/'receipts.json').open('x', encoding='utf8') as f:
        f.write(canonical(receipts)+'\n')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    capture(args.source, args.out)
