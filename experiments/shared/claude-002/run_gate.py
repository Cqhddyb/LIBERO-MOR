"""Run the reproducible 7-item OpenPI pi0-fast (pi0_fast_libero) interface & modality gate."""
from __future__ import annotations

import argparse
from collections import deque
import hashlib
import importlib.metadata as importlib_meta
import json
import os
from pathlib import Path
import sys
import tarfile
import time

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from pifast_worker import (  # noqa: E402
    CHECKPOINT_PUBLIC_ID,
    FAST_REV,
    MANIFEST,
    META,
    NORM,
    SOURCE,
    TOKENIZER,
    build_state8,
    create_pifast_policy,
    install_openpi_runtime_shims,
    sha,
)


def synthetic_inputs(seed: int) -> dict[str, object]:
    rng = np.random.default_rng(seed)
    ext = rng.integers(0, 256, size=(256, 256, 3), dtype=np.uint8)
    wrist = rng.integers(0, 256, size=(256, 256, 3), dtype=np.uint8)
    state8 = build_state8(
        [0.10, -0.04, 0.76],
        [0.996, -0.073, -0.042, 0.015],
        [0.02, -0.02],
    )
    return {
        'observation/image': np.ascontiguousarray(ext[::-1, ::-1]),
        'observation/wrist_image': np.ascontiguousarray(wrist[::-1, ::-1]),
        'observation/state': state8,
        'prompt': 'pick up the ketchup and place it in the basket',
    }


def clone_inputs(
    base: dict[str, object],
    *,
    zero_state: bool = False,
    zero_view: str | None = None,
) -> dict[str, object]:
    out = {
        'observation/image': np.array(base['observation/image'], copy=True),
        'observation/wrist_image': np.array(base['observation/wrist_image'], copy=True),
        'observation/state': np.zeros(8, dtype=np.float32)
        if zero_state
        else np.array(base['observation/state'], copy=True),
        'prompt': str(base['prompt']),
    }
    if zero_view is not None:
        out[zero_view][...] = 0
    return out


def digest_array(arr: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(arr).tobytes()).hexdigest()


def diff_arrays(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.max(np.abs(np.asarray(a, dtype=np.float64) - np.asarray(b, dtype=np.float64))))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--openpi-src', required=True)
    parser.add_argument('--openpi-archive', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--dev-frames', default='', help='Optional npz of real dev task 0 frames for dual-RGB confirmation')
    parser.add_argument('--seed', type=int, default=19002)
    args = parser.parse_args()

    os.environ.setdefault('XLA_PYTHON_CLIENT_PREALLOCATE', 'false')
    xla_flags = os.environ.get('XLA_FLAGS', '').strip()
    if '--xla_gpu_autotune_level=0' not in xla_flags:
        xla_flags = (xla_flags + ' --xla_gpu_autotune_level=0').strip()
        os.environ['XLA_FLAGS'] = xla_flags
    ckpt = Path(args.checkpoint).resolve()
    openpi_src = Path(args.openpi_src).resolve()
    openpi_archive = Path(args.openpi_archive).resolve()

    assert sha(openpi_archive) == SOURCE
    with tarfile.open(openpi_archive) as bundle:
        for member in bundle:
            if member.isfile() and member.name.endswith('.py'):
                assert (openpi_src / member.name).read_bytes() == bundle.extractfile(member).read(), member.name

    tok_file = Path(os.environ['OPENPI_DATA_HOME']) / 'big_vision/paligemma_tokenizer.model'
    norm_file = ckpt / 'assets/physical-intelligence/libero/norm_stats.json'
    meta_file = ckpt / 'params/_METADATA'
    manifest_file = ckpt / 'params/manifest.ocdbt'
    assert sha(tok_file) == TOKENIZER
    assert sha(norm_file) == NORM
    assert sha(meta_file) == META
    assert sha(manifest_file) == MANIFEST

    install_openpi_runtime_shims(openpi_src)
    import jax
    import jax.numpy as jnp
    from openpi.models import model as _model
    from openpi.models.pi0_fast import left_to_right_align, make_attn_mask
    from openpi.models.tokenizer import FASTTokenizer
    from openpi.shared import normalize as openpi_normalize
    from openpi.training import config as training_config

    devices = jax.devices()
    if len(devices) != 1 or devices[0].platform != 'gpu':
        raise RuntimeError(f'Expected 1 JAX CUDA GPU device, got {devices}')
    gpu_name = str(devices[0].device_kind)

    t0 = time.perf_counter()
    cfg = training_config.get_config('pi0_fast_libero')
    policy = create_pifast_policy(cfg, ckpt)
    load_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    # Verify discrete State: token sensitivity directly at the FASTTokenizer level (z-score norm).
    stats = openpi_normalize.load(norm_file.parent)
    fast_tok = FASTTokenizer(cfg.model.max_token_len)
    base = synthetic_inputs(args.seed)
    s_base = np.asarray(base['observation/state'], dtype=np.float32)
    s_zero = np.zeros(8, dtype=np.float32)
    st_norm = stats['state']
    n_base = (s_base - np.asarray(st_norm.mean, dtype=np.float32)) / (np.asarray(st_norm.std, dtype=np.float32) + 1e-6)
    n_zero = (s_zero - np.asarray(st_norm.mean, dtype=np.float32)) / (np.asarray(st_norm.std, dtype=np.float32) + 1e-6)
    tok_base, mask_base, _, _ = fast_tok.tokenize(str(base['prompt']), n_base, None)
    tok_zero, mask_zero, _, _ = fast_tok.tokenize(str(base['prompt']), n_zero, None)
    token_prefix_changed = not np.array_equal(tok_base, tok_zero)
    prompt_token_len = int(np.sum(mask_base))

    def infer_chunk(el: dict[str, object]) -> tuple[np.ndarray, float]:
        ts = time.perf_counter()
        arr = np.asarray(policy.infer(el)['actions'], dtype=np.float32)
        return arr, (time.perf_counter() - ts) * 1000.0

    def prefix_last_logits(el: dict[str, object]) -> np.ndarray:
        inputs = policy._input_transform(jax.tree.map(lambda x: x, el))
        inp_j = jax.tree.map(lambda x: jnp.asarray(x)[np.newaxis, ...], inputs)
        obs = _model.Observation.from_dict(inp_j)
        obs = _model.preprocess_observation(None, obs, train=False, image_keys=list(obs.images.keys()))
        emb, mask, ar_mask = policy._model.embed_inputs(obs)
        attn = make_attn_mask(mask, ar_mask)
        emb, mask, attn = left_to_right_align(emb, mask, attn)
        attn_pad = jnp.pad(attn, ((0, 0), (0, 0), (0, 256)))
        pos = jnp.cumsum(mask, axis=-1) - 1
        plog, _, _ = policy._model.PaliGemma.llm(embedded_prefix=emb, mask=attn_pad, positions=pos, decode=True)
        return np.asarray(plog[0, -1], dtype=np.float32)

    # First call triggers XLA JIT compilation; second + third measure steady-state determinism.
    warmup_chunk, jit_warmup_ms = infer_chunk(base)
    base_chunk, base_ms = infer_chunk(base)
    repeat_chunk, repeat_ms = infer_chunk(base)
    zero_state_chunk, zero_state_ms = infer_chunk(clone_inputs(base, zero_state=True))
    zero_ext_chunk, zero_ext_ms = infer_chunk(clone_inputs(base, zero_view='observation/image'))
    zero_wrist_chunk, zero_wrist_ms = infer_chunk(clone_inputs(base, zero_view='observation/wrist_image'))

    dev_real_rgb_checks: dict[str, dict[str, object]] = {}
    if args.dev_frames:
        arc = np.load(Path(args.dev_frames), allow_pickle=False)
        dev_prompt = 'pick up the alphabet soup and place it in the basket'
        for tag in ('t0', 't36', 't75', 't110'):
            if f'{tag}_ext' not in arc:
                continue
            el = {
                'observation/image': arc[f'{tag}_ext'],
                'observation/wrist_image': arc[f'{tag}_wrist'],
                'observation/state': arc[f'{tag}_state'],
                'prompt': dev_prompt,
            }
            el_ext = clone_inputs(el, zero_view='observation/image')
            el_wr = clone_inputs(el, zero_view='observation/wrist_image')
            c_base, _ = infer_chunk(el)
            c_ext, _ = infer_chunk(el_ext)
            c_wr, _ = infer_chunk(el_wr)
            rec_tag: dict[str, object] = {
                'base_action_sha256': digest_array(c_base),
                'external_zero_action_max_abs_diff': round(diff_arrays(c_base, c_ext), 6),
                'wrist_zero_action_max_abs_diff': round(diff_arrays(c_base, c_wr), 6),
            }
            if tag == 't0':
                l_base = prefix_last_logits(el)
                l_ext = prefix_last_logits(el_ext)
                l_wr = prefix_last_logits(el_wr)
                rec_tag['external_zero_prefix_logits_max_abs_diff'] = round(diff_arrays(l_base, l_ext), 6)
                rec_tag['wrist_zero_prefix_logits_max_abs_diff'] = round(diff_arrays(l_base, l_wr), 6)
            dev_real_rgb_checks[tag] = rec_tag

    # Isolate discrete token effect after removing the linear AbsoluteActions (+state[:6]) shift.
    base_delta_only = base_chunk.copy()
    base_delta_only[:, :6] -= s_base[:6][None, :]
    zero_delta_only = zero_state_chunk.copy()
    discrete_token_only_diff = diff_arrays(base_delta_only, zero_delta_only)

    # Verify frozen replan_horizon=10 queue scheduling over 11 consecutive steps.
    replan_horizon = 10
    queue: deque[np.ndarray] = deque()
    infer_calls = 0
    queue_sizes = []
    scheduled_actions = []
    for _ in range(11):
        if not queue:
            infer_calls += 1
            c, _ = infer_chunk(base)
            for row in c[:replan_horizon]:
                queue.append(np.clip(row[:7], -1.0, 1.0).astype(np.float32))
        scheduled_actions.append(queue.popleft())
        queue_sizes.append(len(queue))

    mem = devices[0].memory_stats() or {}
    alloc_gb = round(float(mem.get('bytes_in_use', 0)) / (1024**3), 3)
    peak_gb = round(float(mem.get('peak_bytes_in_use', 0)) / (1024**3), 3)
    limit_gb = round(float(mem.get('bytes_limit', 0)) / (1024**3), 3)

    packages = {
        pkg: importlib_meta.version(pkg)
        for pkg in (
            'jax',
            'jaxlib',
            'jax-cuda12-plugin',
            'jax-cuda12-pjrt',
            'flax',
            'orbax-checkpoint',
            'transformers',
            'sentencepiece',
            'numpy',
        )
    }

    gates = {
        'load_and_contract': bool(
            cfg.model.action_dim == 7
            and cfg.model.action_horizon == 10
            and cfg.model.max_token_len == 180
            and bool(getattr(cfg.data, 'extra_delta_transform', False)) is True
            and prompt_token_len <= 180
        ),
        'shape_and_finite': bool(
            list(base_chunk.shape) == [10, 7]
            and np.isfinite(base_chunk).all()
            and np.all(np.abs( np.stack(scheduled_actions) ) <= 1.0)
        ),
        'determinism': bool(
            diff_arrays(warmup_chunk, base_chunk) <= 1e-6
            and diff_arrays(base_chunk, repeat_chunk) <= 1e-6
        ),
        'proprio_consumed': bool(
            token_prefix_changed
            and diff_arrays(base_chunk, zero_state_chunk) > 1e-3
            and discrete_token_only_diff > 1e-3
        ),
        'dual_rgb_consumed': bool(
            diff_arrays(base_chunk, zero_ext_chunk) > 0.0
            and diff_arrays(base_chunk, zero_wrist_chunk) > 0.0
            and all(
                float(v['external_zero_action_max_abs_diff']) > 0.0
                and float(v['wrist_zero_action_max_abs_diff']) > 0.0
                for v in dev_real_rgb_checks.values()
            )
        ),
        'queue_scheduling': bool(
            infer_calls == 2
            and queue_sizes == [9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 9]
            and all(list(x.shape) == [7] and np.isfinite(x).all() for x in scheduled_actions)
        ),
        'vram_ceiling': bool(0.0 < peak_gb <= 30.5),
    }

    result = {
        'schema': 'claude-002-pifast-gate-v1',
        'pass': all(gates.values()),
        'upstream_commit': '215abfb',
        'checkpoint_public_id': CHECKPOINT_PUBLIC_ID,
        'config_name': 'pi0_fast_libero',
        'sha256': {
            'openpi_source_archive': SOURCE,
            'norm_stats_json': NORM,
            'params_metadata': META,
            'params_manifest': MANIFEST,
            'paligemma_tokenizer': TOKENIZER,
        },
        'fast_tokenizer_revision': FAST_REV,
        'gpu_name': gpu_name,
        'cuda_visible_devices': os.environ.get('CUDA_VISIBLE_DEVICES', ''),
        'private_overlay_packages': packages,
        'seed': int(args.seed),
        'contract': {
            'action_dim': 7,
            'native_chunk': [10, 7],
            'replan_horizon': replan_horizon,
            'max_token_len': 180,
            'prompt_token_len_sample': prompt_token_len,
            'uses_proprio': True,
            'discrete_state_input': True,
            'extra_delta_transform': True,
            'use_quantile_norm': False,
            'xla_flags': '--xla_gpu_autotune_level=0',
            'norm_stats_ref': 'assets/physical-intelligence/libero/norm_stats.json',
        },
        'dev_real_rgb_checks': dev_real_rgb_checks,
        'load_latency_ms': load_ms,
        'jit_warmup_latency_ms': round(jit_warmup_ms, 3),
        'stateless': {
            'base_shape': list(base_chunk.shape),
            'base_finite': bool(np.isfinite(base_chunk).all()),
            'base_range': [round(float(np.min(base_chunk)), 6), round(float(np.max(base_chunk)), 6)],
            'steady_latency_ms': [
                round(base_ms, 3),
                round(repeat_ms, 3),
                round(zero_state_ms, 3),
                round(zero_ext_ms, 3),
                round(zero_wrist_ms, 3),
            ],
            'warmup_vs_steady_max_abs_diff': diff_arrays(warmup_chunk, base_chunk),
            'repeat_action_max_abs_diff': diff_arrays(base_chunk, repeat_chunk),
            'proprio_token_prefix_changed': bool(token_prefix_changed),
            'proprio_zero_action_max_abs_diff': round(diff_arrays(base_chunk, zero_state_chunk), 6),
            'proprio_discrete_token_only_max_abs_diff': round(discrete_token_only_diff, 6),
            'external_zero_action_max_abs_diff': round(diff_arrays(base_chunk, zero_ext_chunk), 6),
            'wrist_zero_action_max_abs_diff': round(diff_arrays(base_chunk, zero_wrist_chunk), 6),
            'base_action_sha256': digest_array(base_chunk),
        },
        'scheduling': {
            'replan_horizon': replan_horizon,
            'inference_calls_for_eleven_actions': infer_calls,
            'queue_sizes_after_each_action': queue_sizes,
            'all_eleven_clipped_finite': bool(
                np.isfinite(np.stack(scheduled_actions)).all()
                and np.all(np.abs(np.stack(scheduled_actions)) <= 1.0)
            ),
        },
        'vram': {
            'allocated_gb': alloc_gb,
            'peak_gb': peak_gb,
            'limit_gb': limit_gb,
        },
        'gates': gates,
    }

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    if not result['pass']:
        raise RuntimeError(f'pi0-fast gate failed: {gates}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
