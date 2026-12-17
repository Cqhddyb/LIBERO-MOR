"""Interrupt only purpose-built child workers, then compare every saved state field."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import tempfile
import warnings

import numpy as np
import torch

from checkpoint import StopRequest, capture, restore, writer

SEED = 60900
STEPS = 24


def config(device):
    return dict(seed=SEED, steps=STEPS, device=device, version=str(torch.__version__),
                source=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())


def train(folder, device, interrupt, on_step=None):
    stopping = StopRequest()
    cuda = device == 'cuda'
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    if cuda:
        assert torch.cuda.device_count() == 1
    with writer(folder, config(device)) as store:
        saved = store.load()
        random.seed(SEED)
        np.random.seed(SEED)
        torch.manual_seed(SEED)
        model = torch.nn.Sequential(torch.nn.Linear(8, 16), torch.nn.ReLU(), torch.nn.Dropout(.25),
                                    torch.nn.Linear(16, 1)).to(device)
        opt = torch.optim.AdamW(model.parameters(), lr=.002, foreach=False)
        sched = torch.optim.lr_scheduler.StepLR(opt, step_size=6, gamma=.7)
        x = torch.arange(80*8, dtype=torch.float32, device=device).reshape(80, 8) / 640
        cursor = dict(order=[], samples=[], losses=[])
        step = 0
        if saved:
            cursor = restore(saved['state'], model, opt, sched, cuda=cuda)
            step = saved['step']
        print('start', step, flush=True)
        if not saved:
            store.save(0, capture(model, opt, sched, cursor, cuda=cuda))
        committed = step
        while step < STEPS:
            if stopping.requested:
                if step > committed:
                    store.save(step, capture(model, opt, sched, cursor, cuda=cuda))
                return 75
            if step % 10 == 0:
                cursor['order'] = torch.randperm(len(x)).tolist()
            offset = (step % 10) * 8
            idx = cursor['order'][offset:offset+8]
            batch = x[idx]
            noise = .01 * (random.random() + float(np.random.rand()))
            opt.zero_grad(set_to_none=True)
            loss = (model(batch + noise) - batch[:, :1]).square().mean()
            loss.backward()
            opt.step()
            sched.step()
            step += 1
            cursor['samples'].append(idx)
            cursor['losses'].append(loss.item())
            if on_step is not None:
                on_step(step, stopping)
            if step == 10 and interrupt:
                os.kill(os.getpid(), getattr(signal, interrupt))
            if step % 4 == 0 or stopping.requested or step == STEPS:
                store.save(step, capture(model, opt, sched, cursor, cuda=cuda))
                committed = step
    return 0


def identical(a, b):
    if type(a) is not type(b):
        return False
    if torch.is_tensor(a):
        return a.dtype == b.dtype and torch.equal(a, b)
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(identical(v, b[k]) for k, v in a.items())
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(identical(x, y) for x, y in zip(a, b))
    return a == b


def exercise(root, device):
    def run(folder, interrupt='', code=0):
        cmd = [sys.executable, '-B', __file__, '--device', device, '--worker', str(folder)]
        if interrupt:
            cmd += ['--interrupt', interrupt]
        p = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, timeout=120,
                           env=dict(os.environ, CUBLAS_WORKSPACE_CONFIG=':4096:8'))
        assert p.returncode == code, (interrupt, p.returncode, p.stdout)
        return int(p.stdout.strip().splitlines()[-1].split('start ')[1])

    def read(folder):
        with writer(folder, config(device)) as store:
            return store.load()

    base = root / 'control'
    assert run(base) == 0
    ref = read(base)
    assert ref['step'] == STEPS
    trace = ref['state']['cursor']
    result = dict(config=config(device), numpy=np.__version__, control_steps=STEPS,
                  samples=trace['samples'], losses=trace['losses'], restarts={})
    for sig, expected_code, expected_step in [('SIGTERM', 75, 10), ('SIGKILL', -9, 8)]:
        folder = root / sig
        assert run(folder, sig, expected_code) == 0
        before = read(folder)
        assert before['step'] == expected_step
        assert before['state']['cursor']['losses'] == trace['losses'][:expected_step]
        assert run(folder) == expected_step
        after = read(folder)
        equal = {k: identical(v, after['state'][k]) for k, v in ref['state'].items()}
        assert identical(ref, after), equal
        result['restarts'][sig] = dict(exit=expected_code, resume_step=expected_step,
                                       replay_steps=10-expected_step, final_step=after['step'], equal=equal)
        print(sig, result['restarts'][sig], flush=True)
    return result


def integrity(folder):
    def rejects(action, exc):
        try:
            action()
        except exc:
            return True
        raise AssertionError(f'expected {exc}')

    def enter(cfg=None):
        with writer(folder, cfg or {'version': 1}) as other:
            return other.load()

    with writer(folder, {'version': 1}) as store:
        assert store.load() is None
        locked = rejects(enter, BlockingIOError)
        for i in (0, 4, 8):
            store.save(i, {'param': torch.tensor(i)})
    assert len(list(folder.glob('step-*.pt'))) == 2
    (folder / '.saving.tmp').write_bytes(b'interrupted')
    assert enter()['step'] == 8
    bad_config = rejects(lambda: enter({'version': 2}), ValueError)
    with warnings.catch_warnings(record=True) as ignored:
        warnings.simplefilter('always')
        for i in (8, 4):
            next(folder.glob(f'step-{i:012d}-*.pt')).write_bytes(b'corrupt')
            if i == 8:
                assert enter()['step'] == 4
        reject_all = rejects(enter, RuntimeError)
        assert len(ignored) == 3
    return dict(locked=locked, temporary_ignored=True, damaged_latest_fallback=4,
                all_damaged_rejected=reject_all, wrong_config_rejected=bad_config)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--device', choices=['cpu', 'cuda'], required=True)
    p.add_argument('--worker', type=Path)
    p.add_argument('--interrupt', choices=['SIGTERM', 'SIGKILL'])
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error('assertions required')
    if args.worker:
        return train(args.worker, args.device, args.interrupt)
    if not args.output or args.output.exists():
        p.error('choose a new output file')
    with tempfile.TemporaryDirectory(dir=args.output.parent) as tmp:
        root = Path(tmp)
        storage = integrity(root / 'storage')
        result = exercise(root, args.device)
        result['storage'] = storage
        if args.device == 'cuda':
            result['gpu'] = torch.cuda.get_device_name()
        with args.output.open('x', encoding='utf-8') as f:
            json.dump(result, f, indent=2, allow_nan=False)
            f.write('\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
