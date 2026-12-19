"""Isolated OpenPI pi0-fast (pi0_fast_libero) JAX-CUDA worker over local socketpair.

No simulator import, no ground-truth physics access, and no reward or source done signal.
"""
from __future__ import annotations

from collections import deque
import datetime
import hashlib
import importlib.metadata as importlib_meta
import json
import os
from pathlib import Path
import random
import socket
import subprocess
import sys
import tarfile
import types

import numpy as np

IMAGES = ('agentview_image', 'robot0_eye_in_hand_image')
STATE = ('robot0_eef_pos', 'robot0_eef_quat', 'robot0_gripper_qpos')
CHECKPOINT_PUBLIC_ID = 'gs://openpi-assets/checkpoints/pi0_fast_libero'
NORM = '4ece6c43f425c3769b85819a7a4bb025d214dc263a13a6dbeb02cd36dc2cee5e'
META = '862056bfecfe1164b1248c102654e12cb2f8404f37923fcda578e8e93864ed5f'
MANIFEST = 'ad3c9e229aa130f854f99ac07e4277f28f5c9d9cd585ad6b75e9e6aa8e1a7e85'
SOURCE = '01abd0766486589d133dc2662530346d4e29adbef8e9a26c8bd29f3a2627c9e0'
TOKENIZER = '8986bb4f423f07f8c7f70d0dbe3526fb2316056c17bae71b1ea975e77a168fc6'
FAST_REV = 'ec4d7aa71691cac0b8bed6942be45684db2110f4'


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def quat2axisangle(quat: np.ndarray) -> np.ndarray:
    """Robosuite-compatible quaternion (x, y, z, w) -> axis-angle (3,)."""
    q = np.asarray(quat, dtype=np.float64).reshape(-1).copy()
    if q.size < 4:
        return np.zeros(3, dtype=np.float32)
    q[3] = np.clip(q[3], -1.0, 1.0)
    den = np.sqrt(max(0.0, 1.0 - q[3] * q[3]))
    if den < 1e-8:
        return np.zeros(3, dtype=np.float32)
    return ((q[:3] * 2.0 * np.arccos(q[3])) / den).astype(np.float32)


def build_state8(eef_pos, eef_quat, grip) -> np.ndarray:
    pos = np.asarray(eef_pos, dtype=np.float32).reshape(3)
    quat = np.asarray(eef_quat, dtype=np.float32).reshape(4)
    gr = np.asarray(grip, dtype=np.float32).reshape(2)
    aa = np.zeros(3, dtype=np.float32) if float(np.linalg.norm(quat)) < 1e-8 else quat2axisangle(quat)
    return np.concatenate([pos, aa, gr], axis=0).astype(np.float32)


def install_openpi_runtime_shims(openpi_src: Path) -> None:
    if not hasattr(datetime, 'UTC'):
        datetime.UTC = datetime.timezone.utc  # type: ignore[attr-defined]
    for sub in (openpi_src / 'src', openpi_src / 'packages' / 'openpi-client' / 'src'):
        if sub.is_dir() and str(sub) not in sys.path:
            sys.path.insert(0, str(sub))
    for mod_name in (
        'lerobot',
        'lerobot.common',
        'lerobot.common.datasets',
        'lerobot.common.datasets.lerobot_dataset',
    ):
        sys.modules.setdefault(mod_name, types.ModuleType(mod_name))


def create_pifast_policy(cfg, ckpt: Path):
    """Instantiate pi0_fast_libero with z-score normalization (use_quantiles=False).

    openpi@215abfb DataConfigFactory.create_base_config sets
    use_quantile_norm=(model_type != PI0), which accidentally enabled quantile
    normalization for PI0_FAST when PI05 was introduced. The official
    pi0_fast_libero checkpoint was trained with z-score normalization.
    """
    import jax.numpy as jnp
    from openpi import transforms as _transforms
    from openpi.models import model as _model
    from openpi.policies import policy as _policy
    from openpi.training import checkpoints as _checkpoints

    model = cfg.model.load(_model.restore_params(ckpt / 'params', dtype=jnp.bfloat16))
    data_config = cfg.data.create(cfg.assets_dirs, cfg.model)
    assert data_config.asset_id is not None
    norm_stats = _checkpoints.load_norm_stats(ckpt / 'assets', data_config.asset_id)
    return _policy.Policy(
        model,
        transforms=[
            _transforms.InjectDefaultPrompt(None),
            *data_config.data_transforms.inputs,
            _transforms.Normalize(norm_stats, use_quantiles=False),
            *data_config.model_transforms.inputs,
        ],
        output_transforms=[
            *data_config.model_transforms.outputs,
            _transforms.Unnormalize(norm_stats, use_quantiles=False),
            *data_config.data_transforms.outputs,
        ],
        metadata=cfg.policy_metadata,
    )


def send(io, data) -> None:
    io.write(json.dumps(data, allow_nan=False).encode() + b'\n')
    io.flush()


class PiFast:
    def __init__(self, horizon: int = 10):
        assert horizon in (5, 10), f'Unsupported horizon: {horizon}'
        self.horizon = int(horizon)
        left, right = socket.socketpair()
        xla_flags = os.environ.get('XLA_FLAGS', '').strip()
        if '--xla_gpu_autotune_level=0' not in xla_flags:
            xla_flags = (xla_flags + ' --xla_gpu_autotune_level=0').strip()
        env = dict(
            os.environ,
            PYTHONPATH=os.environ.get('PIFAST_MODULES', ''),
            PIFAST_HORIZON=str(self.horizon),
            XLA_PYTHON_CLIENT_PREALLOCATE='false',
            XLA_FLAGS=xla_flags,
        )
        with left, right:
            left.settimeout(600)
            self.proc = subprocess.Popen(
                [env['PIFAST_PYTHON'], __file__, str(right.fileno())],
                pass_fds=(right.fileno(),),
                env=env,
            )
            self.io = left.makefile('rwb')
        line = self.io.readline()
        if not line:
            rc = self.proc.poll()
            raise RuntimeError(f'pifast_worker exited early during startup (rc={rc})')
        self.info = json.loads(line)
        assert self.info['horizon'] == self.horizon

    def reset(self, seed: int) -> int:
        send(self.io, dict(seed=int(seed)))
        before, after = json.loads(self.io.readline())
        assert after == 0
        return int(before)

    def step(self, obs, instruction: str):
        send(self.io, dict(language=str(instruction), state=[obs[k].tolist() for k in STATE]))
        for k in IMAGES:
            self.io.write(obs[k].tobytes())
        self.io.flush()
        action, size, chunk = json.loads(self.io.readline())
        return np.asarray(action, dtype=np.float32), int(size), chunk

    def close(self) -> None:
        self.io.close()
        assert self.proc.wait(timeout=60) == 0


def worker(io) -> None:
    horizon = int(os.environ.get('PIFAST_HORIZON', '10'))
    assert horizon in (5, 10)
    xla_flags = os.environ.get('XLA_FLAGS', '')
    assert '--xla_gpu_autotune_level=0' in xla_flags, f'Deterministic XLA flag missing: {xla_flags!r}'
    gate = json.loads(Path(os.environ['PIFAST_GATE']).read_bytes())
    assert gate['pass'] and gate['upstream_commit'] == '215abfb'
    assert gate['checkpoint_public_id'] == CHECKPOINT_PUBLIC_ID

    src = Path(os.environ['PIFAST_OPENPI_SRC']).resolve()
    archive = Path(os.environ['PIFAST_OPENPI_ARCHIVE']).resolve()
    ckpt = Path(os.environ['PIFAST_CKPT']).resolve()

    assert sha(archive) == SOURCE
    with tarfile.open(archive) as bundle:
        for member in bundle:
            if member.isfile() and member.name.endswith('.py'):
                assert (src / member.name).read_bytes() == bundle.extractfile(member).read(), member.name

    assert sha(Path(os.environ['OPENPI_DATA_HOME']) / 'big_vision/paligemma_tokenizer.model') == TOKENIZER
    assert sha(ckpt / 'assets/physical-intelligence/libero/norm_stats.json') == NORM
    assert sha(ckpt / 'params/_METADATA') == META
    assert sha(ckpt / 'params/manifest.ocdbt') == MANIFEST

    install_openpi_runtime_shims(src)
    import jax

    devices = jax.devices()
    assert len(devices) == 1 and devices[0].platform == 'gpu', devices
    gpu_name = str(devices[0].device_kind)
    assert gpu_name.endswith(('RTX 4090', 'RTX 5090', 'RTX 5090 D')), gpu_name

    from openpi.training import config as training_config

    cfg = training_config.get_config('pi0_fast_libero')
    assert cfg.model.action_dim == 7 and cfg.model.action_horizon == 10 and cfg.model.max_token_len == 180
    assert bool(getattr(cfg.data, 'extra_delta_transform', False)) is True
    policy = create_pifast_policy(cfg, ckpt)

    jax_ver = importlib_meta.version('jax')
    orbax_ver = importlib_meta.version('orbax-checkpoint')
    flax_ver = importlib_meta.version('flax')
    send(
        io,
        dict(
            checkpoint=CHECKPOINT_PUBLIC_ID,
            config_name='pi0_fast_libero',
            openpi='215abfb',
            params_meta=META,
            params_manifest=MANIFEST,
            norm=NORM,
            tokenizer=TOKENIZER,
            fast_tokenizer_rev=FAST_REV,
            source=SOURCE,
            worker_sha256=sha(Path(__file__)),
            gpu=gpu_name,
            jax=jax_ver,
            flax=flax_ver,
            orbax=orbax_ver,
            native=[10, 7],
            horizon=horizon,
            uses_proprio=True,
            discrete_state_input=True,
            extra_delta_transform=True,
            use_quantile_norm=False,
            xla_flags='--xla_gpu_autotune_level=0',
            precision='bfloat16',
        ),
    )

    queue: deque[np.ndarray] = deque()
    dev0 = devices[0]
    while line := io.readline():
        msg = json.loads(line)
        if 'seed' in msg:
            before = len(queue)
            queue.clear()
            random.seed(msg['seed'])
            np.random.seed(msg['seed'])
            send(io, [before, len(queue)])
            continue

        state8 = build_state8(*msg['state'])
        raw_ext = np.frombuffer(io.read(256 * 256 * 3), np.uint8).reshape(256, 256, 3)
        raw_wrist = np.frombuffer(io.read(256 * 256 * 3), np.uint8).reshape(256, 256, 3)
        img_ext = np.ascontiguousarray(raw_ext[::-1, ::-1])
        img_wrist = np.ascontiguousarray(raw_wrist[::-1, ::-1])

        new_chunk = None
        if not queue:
            element = {
                'observation/image': img_ext,
                'observation/wrist_image': img_wrist,
                'observation/state': state8,
                'prompt': str(msg['language']),
            }
            out = policy.infer(element)
            raw = np.asarray(out['actions'], dtype=np.float32)
            assert raw.shape == (10, 7) and np.isfinite(raw).all()
            new_chunk = raw.copy()
            for row in raw[:horizon]:
                queue.append(np.clip(row[:7], -1.0, 1.0).astype(np.float32))
            mem = dev0.memory_stats() or {}
            if 'peak_bytes_in_use' in mem:
                assert int(mem['peak_bytes_in_use']) <= int(30.5 * (2**30))

        action = queue.popleft()
        send(io, [action.tolist(), len(queue), new_chunk.tolist() if new_chunk is not None else None])


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions required')
    with socket.socket(fileno=int(sys.argv[1])) as sock, sock.makefile('rwb') as stream:
        worker(stream)
