"""Single-writer POSIX checkpoints for a single-process PyTorch trainer."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import re
import signal
import warnings

import numpy as np
import torch


def checksum(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(8 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def commit(tmp, final):
    os.replace(tmp, final)
    fd = os.open(final.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def writer(folder, config):
    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    with (root / '.writer').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        spec = json.dumps(config, sort_keys=True, allow_nan=False).encode()
        marker = root / 'run.json'
        if marker.exists():
            if marker.read_bytes() != spec:
                raise ValueError('incompatible run configuration')
        else:
            if any(root.glob('step-*.pt')):
                raise ValueError('missing run configuration')
            tmp = root / '.run.tmp'
            with tmp.open('wb') as f:
                f.write(spec)
                f.flush()
                os.fsync(f.fileno())
            commit(tmp, marker)
        store = Store(root, hashlib.sha256(spec).hexdigest())
        try:
            yield store
        finally:
            store.active = False


class Store:
    def __init__(self, root, key):
        self.root, self.key = root, key
        self.active, self.loaded, self.latest = True, False, None

    def load(self):
        if not self.active:
            raise RuntimeError('writer lock released')
        paths = sorted(self.root.glob('step-*.pt'), reverse=True)
        for path in paths:
            match = re.fullmatch(r'step-(\d{12})-([0-9a-f]{64})\.pt', path.name)
            if not match or checksum(path) != match[2]:
                warnings.warn(f'ignoring damaged checkpoint {path.name}')
                continue
            record = torch.load(path, map_location='cpu', weights_only=True)
            if record['run'] != self.key or record['step'] != int(match[1]):
                raise ValueError('checkpoint identity mismatch')
            self.loaded, self.latest = True, path
            return record
        if paths:
            raise RuntimeError('all committed checkpoints damaged')
        self.loaded = True
        return None

    def save(self, step, state):
        if not self.active or not self.loaded:
            raise RuntimeError('load under the writer lock before saving')
        if type(step) is not int or not 0 <= step < 10**12:
            raise ValueError('invalid step')
        if self.latest and step <= int(self.latest.name.split('-')[1]):
            raise ValueError('step must advance')
        tmp = self.root / '.saving.tmp'
        with tmp.open('wb') as f:
            torch.save(dict(step=step, run=self.key, state=state), f)
            f.flush()
            os.fsync(f.fileno())
        dest = self.root / f'step-{step:012d}-{checksum(tmp)}.pt'
        commit(tmp, dest)
        # The old verified version survives publication and any interrupted cleanup.
        previous, self.latest = self.latest, dest
        for path in self.root.glob('step-*.pt'):
            if path not in (previous, dest) and re.fullmatch(r'step-\d{12}-[0-9a-f]{64}\.pt', path.name):
                path.unlink()


class StopRequest:
    """Install on the worker's main thread. Check after a complete optimizer step."""
    def __init__(self):
        self.requested = False
        for sig in (signal.SIGTERM, signal.SIGUSR1):
            signal.signal(sig, self._request)

    def _request(self, signum, frame):
        self.requested = True


def capture(model, optimizer, scheduler, cursor, *, scaler=None, cuda=False):
    kind, keys, pos, has_gauss, cached = np.random.get_state()
    return dict(model=model.state_dict(), optimizer=optimizer.state_dict(),
                scheduler=scheduler.state_dict(), scaler=scaler.state_dict() if scaler is not None else None,
                cursor=cursor, python=random.getstate(), numpy=(kind, keys.tolist(), pos, has_gauss, cached),
                torch=torch.get_rng_state(), cuda=torch.cuda.get_rng_state() if cuda else None)


def restore(state, model, optimizer, scheduler, *, scaler=None, cuda=False):
    if (state['scaler'] is None) != (scaler is None) or (state['cuda'] is not None) != cuda:
        raise ValueError('scaler or device mismatch')
    model.load_state_dict(state['model'])
    optimizer.load_state_dict(state['optimizer'])
    scheduler.load_state_dict(state['scheduler'])
    if scaler is not None:
        scaler.load_state_dict(state['scaler'])
    random.setstate(state['python'])
    np.random.set_state(state['numpy'])
    torch.set_rng_state(state['torch'])
    if cuda:
        torch.cuda.set_rng_state(state['cuda'])
    return state['cursor']
