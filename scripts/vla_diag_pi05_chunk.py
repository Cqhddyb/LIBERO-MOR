"""Pinned, offline JAX pi05_libero adapter for vla_diag_worker (no simulator)."""
from __future__ import annotations

from contextlib import contextmanager
import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

INTERFACE = dict(name='pi05-libero-JAX', wrist=True, uses_language=True, uses_proprio=False, horizon=5,
                 revision='d9104dfdea46eca2fadf05ec7fc478b19d39b19aa8dfda0e6adedcd6d6b6efac')
OPENPI = '215abfb217dbac7d5f1273282331b9b1866c0479'
SOURCE = '81dcada62feb737a37faf3d5ef13c3bf2733c6a1250e70a6139aa051ea53e106'
TOKENIZER = '8986bb4f423f07f8c7f70d0dbe3526fb2316056c17bae71b1ea975e77a168fc6'
FRONT, WRIST = 'agentview_image', 'robot0_eye_in_hand_image'
SEED = 60500


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def sha(p):
    need(p.resolve(strict=True) == p and p.is_file(), 'unexpected file or link')
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(4 << 20), b''):
            h.update(block)
    return h.hexdigest()


def tree(root, suffix):
    need(root.resolve(strict=True) == root and root.is_dir(), 'absolute real directory required')
    files = []
    for base, dirs, names in os.walk(root):
        need(not any((Path(base)/x).is_symlink() for x in dirs + names), 'link in asset tree')
        files.extend(Path(base)/name for name in names if name.endswith(suffix))
    return sorted(files)


def assets(source, checkpoint, tokenizer):
    files = [dict(path=p.relative_to(checkpoint).as_posix(), size=p.stat().st_size, sha256=sha(p))
             for p in tree(checkpoint, '')]
    need(len(files) == 16 and digest(files) == INTERFACE['revision'], 'checkpoint or normalization changed')
    need(sha(tokenizer) == TOKENIZER, 'different tokenizer')
    paths = (source/'src/openpi', source/'packages/openpi-client/src')
    code = {p.relative_to(source).as_posix(): sha(p) for d in paths for p in tree(d, '.py')}
    need(len(code) == 68 and digest(code) == SOURCE, 'different client or policy code')
    return code


def observation(obs, tools):
    need(type(obs) is dict and set(obs) == {'instruction', FRONT, WRIST}, 'only language and both raw views')
    text = obs['instruction']
    need(type(text) is str and text.strip() and '\0' not in text, 'missing instruction')

    def rgb(view):
        x = obs[view]
        need(type(x) is np.ndarray and x.shape == (256, 256, 3) and x.dtype == np.uint8, 'expected raw RGB256')
        im = tools.resize_with_pad(np.ascontiguousarray(x[::-1, ::-1]), 224, 224)
        need(im.shape == (224, 224, 3) and im.dtype == np.uint8, 'image transform drift')
        return im
    # Required by the SDK. Never receive the real robot state on this wire.
    return {'prompt': text, 'observation/image': rgb(FRONT), 'observation/wrist_image': rgb(WRIST),
            'observation/state': np.zeros(8, dtype=np.float32)}


def native(result):
    need(isinstance(result, dict) and 'actions' in result, 'missing actions')
    raw = np.asarray(result['actions'])
    need(raw.shape == (10, 7) and raw.dtype.kind == 'f' and np.isfinite(raw).all(), 'invalid native block')
    with np.errstate(over='ignore'):
        raw = np.array(raw, dtype=np.float32, order='C', copy=True)
    need(np.isfinite(raw).all(), 'float32 overflow')
    return raw


def commands(result):
    # Already de-normalized by LiberoOutputs. No gripper inversion or thresholding.
    return np.clip(native(result)[:5], -1., 1.)


def contract(cfg, model):
    need(cfg.name == 'pi05_libero' and cfg.model.pi05 is True and cfg.model.discrete_state_input is False and
         cfg.model.action_horizon == 10 and cfg.data.extra_delta_transform is False and
         cfg.data.repo_id == 'physical-intelligence/libero', 'wrong training contract')
    need(model._is_pytorch_model is False and model._model.pi05 is True and hasattr(model, '_rng') and
         not hasattr(model._model, 'state_proj'), 'unexpected backend or state path')


@contextmanager
def local_only(download, cfg, root, tokenizer):
    """Keep the trained-policy loader, but resolve every resource without cache writes or network."""
    norms = root/'assets/physical-intelligence/libero'
    lookup = {str(root): root, str(norms): norms, str(cfg.assets_dirs/'physical-intelligence/libero'): norms,
              'gs://big_vision/paligemma_tokenizer.model': tokenizer}

    def fetch(url, **kwargs):
        need(str(url) in lookup and not kwargs.get('force_download'), 'unregistered resource')
        return lookup[str(url)]
    with patch.object(download, 'maybe_download', fetch):
        yield


def sources(source, code):
    for k, m in tuple(sys.modules.items()):
        if k.split('.')[0] in ('openpi', 'openpi_client') and getattr(m, '__file__', None):
            p = Path(m.__file__)
            need(p.is_relative_to(source) and code.get(p.relative_to(source).as_posix()) == sha(p), 'source shadow')


def load():
    source, root, tok = [Path(os.environ['VLA_PI05_' + k]) for k in ('SOURCE', 'CHECKPOINT', 'TOKENIZER')]
    code = assets(source, root, tok)
    need(not any(k.split('.')[0] in ('openpi', 'openpi_client') for k in sys.modules), 'preloaded OpenPI')
    sys.path[:0] = [str(source/'src'), str(source/'packages/openpi-client/src')]
    import jax
    need(len(jax.devices()) == 1 and jax.devices()[0].platform == 'gpu', 'one visible JAX GPU required')
    # Python 3.10 lacks datetime.UTC; the upstream download module uses it only at import time.
    with patch.object(datetime, 'UTC', datetime.timezone.utc, create=True):
        from openpi.shared import download
        from openpi.training import config
        from openpi.policies import policy_config
        from openpi_client import image_tools
    sources(source, code)
    cfg = config.get_config('pi05_libero')
    with local_only(download, cfg, root, tok):
        model = policy_config.create_trained_policy(cfg, str(root))
    sources(source, code)
    contract(cfg, model)
    return model, image_tools, jax.random.key


class Policy:
    """The host queues exactly five ticks. No other action queue exists on this side."""
    def __init__(self):
        self.model, self.tools, self.key = load()
        self.started = False

    def reset(self):
        self.model._rng = self.key(SEED)
        self.started = True

    def predict(self, obs):
        need(self.started, 'reset before predicting')
        return commands(self.model.infer(observation(obs, self.tools)))
