"""Fail-closed checks for the two extension policies and the tool agent only."""
from __future__ import annotations

import ctypes as ct
import hashlib
import os
import json
from pathlib import Path

import numpy as np

PINS = json.loads(Path(__file__).with_name('expansion_pins.json').read_text(encoding='utf-8'))
MANIFEST_HASH = 'dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84'
TBD_SOURCE = '68b192db62cc934dfb6bcc73c4841c6ab8f1ac5ce7c798e26e75a22f9071530a'
# Architecture length != execution horizon. See codex-024 step 03.
NATIVE = {'tbdvla': (16, 12), 'molmoact2_libero': (10, 10)}


def verify_snapshot(path, key):
    """Check all runtime files *before* importing any custom checkpoint code."""
    root = Path(path).resolve(strict=True)
    pin = PINS[key]
    allowed = set(pin['files']) | {'README.md', '.gitattributes', 'SHA256SUMS', '__pycache__'}
    extra = {p.name for p in root.iterdir()} - allowed
    if extra:
        raise ValueError(f'Unpinned snapshot entries: {sorted(extra)}')
    for name, (size, oid) in pin['files'].items():
        p = root / name
        if not p.is_file() or p.stat().st_size != size:
            raise ValueError(f'Missing or incomplete {key}/{name}')
        # Hub Git files are indexed by the Git blob object id, LFS by raw SHA-256.
        h = hashlib.sha256() if len(oid) == 64 else hashlib.sha1(f'blob {size}\0'.encode())
        with p.open('rb') as f:
            for block in iter(lambda: f.read(8 << 20), b''):
                h.update(block)
        if h.hexdigest() != oid:
            raise ValueError(f'Content mismatch: {key}/{name}')
    return pin['revision']


def tbd_source(path):
    root = Path(path).resolve(strict=True)
    h = hashlib.sha256()
    for p in sorted((root / 'src/lerobot').rglob('*.py')):
        h.update(p.relative_to(root).as_posix().encode() + b'\0' + hashlib.sha256(p.read_bytes()).digest())
    if h.hexdigest() != TBD_SOURCE:
        raise ValueError('Unexpected TBD-VLA/lerobot source tree')
    return root / 'src'


def check_manifest(payload):
    content = {k: v for k, v in payload.items() if k != 'manifest_sha256'}
    digest = hashlib.sha256(json.dumps(content, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if payload.get('manifest_sha256') != MANIFEST_HASH or digest != MANIFEST_HASH:
        raise ValueError('Not the frozen Core-560 manifest')
    if len({e['episode_id'] for e in payload['episodes']}) != 560:
        raise ValueError('Unexpected episode count')


def checked_chunk(raw, steps):
    x = np.asarray(raw)
    if x.shape == (1, steps, 7):
        x = x[0]
    if x.shape != (steps, 7) or x.dtype.kind != 'f' or not np.isfinite(x).all():
        raise ValueError(f'Invalid native action chunk: {x.shape} {x.dtype}')
    # Same actuator saturation as the existing continuous-action adapters.
    return np.clip(x, -1., 1.).astype(np.float32)


def camera_pair(external, wrist):
    images = []
    for raw in (external, wrist):
        if raw.shape != (256, 256, 3) or raw.dtype != np.uint8:
            raise ValueError('Expected 256x256 uint8 RGB')
        images.append(np.ascontiguousarray(raw[::-1, ::-1]))
    return images


def check_gate(model, info, chunks):
    native, horizon = NATIVE[model]
    if (info['native_chunk_size'], info['replan_horizon']) != (native, horizon):
        raise ValueError('Native chunk or execution horizon mismatch')
    if info['mujoco_imported_in_worker'] or info['simulator_modules'] or not info['gpu_name'].startswith('NVIDIA'):
        raise ValueError('Worker isolation or GPU check failed')
    for x in chunks:
        if x.shape != (horizon, 7) or not np.isfinite(x).all() or np.abs(x).max() > 1.:
            raise ValueError('Invalid IPC action')
    a, b, state, wrist, language, external = chunks
    if not np.array_equal(a, b):
        raise ValueError('Same seed did not reproduce actions')
    for name, value in [('proprio', state), ('wrist', wrist), ('language', language), ('agentview', external)]:
        if np.array_equal(a, value):
            raise ValueError(f'No measured response to {name} perturbation')


def _egl_cuda_ordinals():
    """Enumerate EGL ordinals under the *same* visibility mask as the worker."""
    egl = ct.CDLL('libEGL.so.1')
    egl.eglGetProcAddress.restype = ct.c_void_p
    egl.eglGetProcAddress.argtypes = [ct.c_char_p]

    def proc(name, *args):
        addr = egl.eglGetProcAddress(name)
        if not addr:
            raise RuntimeError(f'Missing EGL function {name!r}')
        return ct.CFUNCTYPE(ct.c_uint, *args)(addr)

    query = proc(b'eglQueryDevicesEXT', ct.c_int, ct.POINTER(ct.c_void_p), ct.POINTER(ct.c_int))
    attrib = proc(b'eglQueryDeviceAttribEXT', ct.c_void_p, ct.c_int, ct.POINTER(ct.c_ssize_t))
    count = ct.c_int()
    if not query(0, None, ct.byref(count)) or count.value < 1:
        raise RuntimeError('No EGL devices')
    devices = (ct.c_void_p * count.value)()
    if not query(len(devices), devices, ct.byref(count)) or count.value != len(devices):
        raise RuntimeError('Incomplete EGL enumeration')
    cuda = ct.c_ssize_t()
    # EGL_CUDA_DEVICE_NV (0x323A). Skip software and non-CUDA devices.
    return {i: cuda.value for i, dev in enumerate(devices) if attrib(dev, 0x323A, ct.byref(cuda))}


def resolve_egl_device(gpu):
    """Called before the first simulator import; never infer EGL order from PCI order."""
    if gpu < 0 or os.environ.get('CUDA_VISIBLE_DEVICES') != str(gpu):
        raise ValueError('Expected exactly the selected CUDA device')
    mapping = _egl_cuda_ordinals()
    if len(mapping) != 1 or list(mapping.values()) != [0]:
        raise RuntimeError(f'Cannot uniquely bind EGL to visible cuda:0: {mapping}')
    return next(iter(mapping))
