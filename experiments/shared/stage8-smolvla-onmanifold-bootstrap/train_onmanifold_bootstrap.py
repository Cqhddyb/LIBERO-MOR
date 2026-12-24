"""Equal-budget full-parameter SmolVLA trainer for Stage 8 On-Manifold Policy-Bootstrapped Repair.

Supports exact per-pool micro-batch allocation via repeatable --repair-specs <dir>:<micro_batch>:
- onmanifold_drop_6p25:           14 clean37 + 1 dev0..2 human anchor + 1 P_onmanifold_drop_recov (6.25% repair)
- onmanifold_drop_12p5:           13 clean37 + 1 dev0..2 human anchor + 2 P_onmanifold_drop_recov (12.5% repair)
- onmanifold_swap_e1_6p25:        14 clean37 + 1 dev0..2 human anchor + 1 P_onmanifold_swap_e1 (6.25% repair)
- onmanifold_joint_swap_drop_12p5: 13 clean37 + 1 dev0..2 human anchor + 1 P_onmanifold_swap_e1 + 1 P_onmanifold_drop_recov (12.5%, 1:1)

All four arms run full-parameter fine-tuning (402.7M trainable parameters) from official
lerobot/smolvla_libero under the exact Stage 8 compute budget (2,000 steps, B_global=64,
peak_lr=1.5e-5 -> min_lr=1.5e-6, warmup=200, seed=60500).

Stage 8B can set --dev-prefix-frames to restrict the dev anchor to the first
N frames of each official dev episode. The default 0 preserves the Stage 8
uniform-over-all-dev-frames behavior.

Strict data & holdout isolation:
- Clean replay excludes sealed libero_object holdout tasks 7-9 (37 unsealed official tasks only).
- Dev human clean anchor samples exclusively from official dev tasks 0-2.
- Every repair pool manifest must certify action_source=='policy_closed_loop_onmanifold',
  sealed_holdout_touched=False, diagnostic_tasks_touched=False, sealed_prompt_strings_present=False,
  dev-only tasks 0-2, strict_verified=True, and max_other_run < 3.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import random
import signal
import sys
import time
import types
from typing import Any

import numpy as np

HERE = Path(__file__).resolve().parent
SHARED = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(SHARED / 'claude-003'))
sys.path.insert(0, str(SHARED / 'claude-004'))

from collect_clean_safe_demos import is_sealed_prompt_or_target  # noqa: E402
from collect_onmanifold_rollouts import ACTION_SOURCE_TAG  # noqa: E402
from train_stage8_clean_safe import filter_dev_clean_anchor_indices  # noqa: E402
from train_stage8_smolvla import (  # noqa: E402
    DEV_SOURCE_TASKS,
    DEV_TASKS,
    SEALED_SOURCE_TASKS,
    cosine_lr,
    filter_unsealed_task_indices,
    sha256_file,
)

ARM_CHOICES = (
    'onmanifold_drop_6p25',
    'onmanifold_drop_12p5',
    'onmanifold_swap_e1_6p25',
    'onmanifold_joint_swap_drop_12p5',
)


def parse_repair_specs(raw_specs: list[str]) -> list[tuple[Path, int]]:
    """Parse '<demo_dir>:<micro_batch>' specifications using rightmost colon split."""
    if not raw_specs:
        raise ValueError('At least one --repair-specs <dir>:<micro_batch> entry is required')
    parsed: list[tuple[Path, int]] = []
    for raw in raw_specs:
        if ':' not in raw:
            raise ValueError(f'Invalid --repair-specs item (expected <dir>:<micro_batch>): {raw!r}')
        dir_str, mb_str = raw.rsplit(':', 1)
        mb = int(mb_str)
        if mb <= 0 or not dir_str.strip():
            raise ValueError(f'Invalid --repair-specs directory or micro-batch: {raw!r}')
        parsed.append((Path(dir_str), mb))
    return parsed


def validate_onmanifold_manifest(manifest: dict[str, Any]) -> None:
    """Enforce strict dev-only, holdout-free, zero-collateral, on-manifold policy rollout provenance."""
    if manifest.get('sealed_holdout_touched') is not False:
        raise ValueError('Manifest does not certify sealed_holdout_touched=False')
    if manifest.get('diagnostic_tasks_touched') is not False:
        raise ValueError('Manifest does not certify diagnostic_tasks_touched=False')
    if manifest.get('sealed_prompt_strings_present') is not False:
        raise ValueError('Manifest does not certify sealed_prompt_strings_present=False')
    if manifest.get('action_source') != ACTION_SOURCE_TAG:
        raise ValueError(f'Expected action_source={ACTION_SOURCE_TAG!r}, got {manifest.get("action_source")!r}')
    eps = manifest.get('episodes', [])
    if not eps:
        raise ValueError('Manifest has zero episodes')
    for ep in eps:
        tid = int(ep['task_id'])
        if tid not in DEV_TASKS:
            raise ValueError(f'Non-dev task_id={tid} in manifest')
        src_task = str(ep.get('source_task', '')).strip()
        if src_task in SEALED_SOURCE_TASKS or src_task not in DEV_SOURCE_TASKS:
            raise ValueError(f'Non-dev source_task={src_task!r} in manifest')
        if is_sealed_prompt_or_target(str(ep.get('task', '')), str(ep.get('target', ''))):
            raise ValueError(f'Sealed holdout prompt/target leaked into manifest: {ep}')
        if ep.get('strict_verified') is not True:
            raise ValueError(f'Episode is not strict_verified=True: {ep}')
        if int(ep.get('max_other_run', 99)) >= 3:
            raise ValueError(f'Episode violates zero-collateral bound (max_other_run < 3): {ep}')
        if ep.get('action_source') != ACTION_SOURCE_TAG:
            raise ValueError(f'Episode action_source mismatch: {ep}')


def filter_dev_prefix_anchor_indices(
    tasks: list[str], task_idx: np.ndarray, ep_end: np.ndarray, prefix_frames: int,
) -> tuple[np.ndarray, list[int]]:
    """Return only the first prefix_frames of each dev episode.

    The Stage 8 mmap stores an exclusive episode end index per frame. Reconstruct
    episode starts from that boundary instead of assuming a fixed episode
    length, then apply the dev-task filter. This keeps the prefix anchor local
    to each trajectory and avoids sampling a middle or terminal frame by
    accident.
    """
    if int(prefix_frames) <= 0:
        raise ValueError(f'prefix_frames must be positive, got {prefix_frames}')
    task_idx = np.asarray(task_idx)
    ep_end = np.asarray(ep_end)
    if task_idx.ndim != 1 or ep_end.ndim != 1 or task_idx.shape[0] != ep_end.shape[0]:
        raise ValueError('task_idx and ep_end must be one-dimensional arrays of equal length')
    _, dev_ids = filter_dev_clean_anchor_indices(tasks, task_idx)
    n = int(task_idx.shape[0])
    starts = np.empty(n, dtype=np.int64)
    start = 0
    previous_end = None
    for i, raw_end in enumerate(ep_end.tolist()):
        end = int(raw_end)
        if i == 0 or end != previous_end:
            start = i
        starts[i] = start
        previous_end = end
    relative = np.arange(n, dtype=np.int64) - starts
    mask = np.isin(task_idx, np.asarray(dev_ids, dtype=task_idx.dtype))
    mask &= relative < int(prefix_frames)
    indices = np.flatnonzero(mask).astype(np.int64)
    if indices.size == 0:
        raise ValueError('No dev prefix frames found')
    return indices, dev_ids


def main() -> int:
    parser = argparse.ArgumentParser(description='Stage 8 on-manifold policy-bootstrapped SmolVLA trainer.')
    parser.add_argument('--arm', required=True, choices=ARM_CHOICES)
    parser.add_argument('--base-checkpoint', required=True)
    parser.add_argument('--mmap-cache-dir', required=True)
    parser.add_argument('--repair-specs', nargs='+', required=True, help='One or more <pool_dir>:<micro_batch> specs')
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--steps', type=int, default=2000)
    parser.add_argument('--global-batch-size', type=int, default=64)
    parser.add_argument('--clean-micro-batch', type=int, default=14)
    parser.add_argument('--dev-anchor-micro-batch', type=int, default=1)
    parser.add_argument('--dev-prefix-frames', type=int, default=0,
                        help='If positive, restrict dev anchors to the first N frames of each episode.')
    parser.add_argument('--peak-lr', type=float, default=1.5e-5)
    parser.add_argument('--min-lr', type=float, default=1.5e-6)
    parser.add_argument('--warmup-steps', type=int, default=200)
    parser.add_argument('--seed', type=int, default=60500)
    parser.add_argument('--num-workers', type=int, default=4)
    parser.add_argument('--log-every', type=int, default=100)
    parser.add_argument('--save-mid-step', type=int, default=1000)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--no-compile', action='store_true')
    args = parser.parse_args()

    import torch
    import torch.nn.functional as F
    from torch.utils.data import DataLoader, Dataset
    from lerobot.configs.policies import PreTrainedConfig
    from lerobot.policies.factory import make_pre_post_processors
    from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy

    repair_specs = parse_repair_specs(args.repair_specs)
    clean_mb = int(args.clean_micro_batch)
    anchor_mb = int(args.dev_anchor_micro_batch)
    repair_mb_total = sum(mb for _, mb in repair_specs)
    assert clean_mb > 0 and anchor_mb >= 0 and repair_mb_total > 0
    micro_bs = clean_mb + anchor_mb + repair_mb_total
    if args.global_batch_size % micro_bs != 0:
        raise ValueError(f'global_batch_size={args.global_batch_size} not divisible by micro_bs={micro_bs}')
    grad_accum = args.global_batch_size // micro_bs

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    torch.cuda.manual_seed_all(args.seed)
    torch.backends.cuda.matmul.allow_tf32 = True
    torch.backends.cudnn.allow_tf32 = True

    def patch_sdpa(pol: Any) -> None:
        def sdpa_forward(self, attention_mask, batch_size, head_dim, query_states, key_states, value_states):
            num_kv_heads = key_states.shape[2]
            num_q_heads = query_states.shape[2]
            num_kv_groups = num_q_heads // num_kv_heads
            q = query_states.transpose(1, 2)
            k = key_states.transpose(1, 2)
            v = value_states.transpose(1, 2)
            if num_kv_groups > 1:
                k = k.repeat_interleave(num_kv_groups, dim=1)
                v = v.repeat_interleave(num_kv_groups, dim=1)
            q = q.to(v.dtype)
            k = k.to(v.dtype)
            out = F.scaled_dot_product_attention(q, k, v, attn_mask=attention_mask[:, None, :, :])
            return out.transpose(1, 2).reshape(batch_size, -1, num_q_heads * head_dim)

        pol.model.vlm_with_expert.eager_attention_forward = types.MethodType(sdpa_forward, pol.model.vlm_with_expert)

    class IndexedMmapDataset(Dataset):
        def __init__(self, cache_dir: Path, allowed_indices: np.ndarray, active_tasks: list[str], chunk_size: int = 50):
            self.cache_dir = Path(cache_dir)
            self.chunk_size = int(chunk_size)
            self.states = np.load(self.cache_dir / 'states.npy', mmap_mode='r')
            self.actions = np.load(self.cache_dir / 'actions.npy', mmap_mode='r')
            self.task_idx = task_idx_np
            self.ep_end = ep_end_np
            self.tasks = tasks_json
            self.n_total = int(self.states.shape[0])
            self.allowed_indices = allowed_indices
            self.active_tasks = active_tasks
            self._img1 = None
            self._img2 = None

        def _ensure_mmap(self):
            if self._img1 is None:
                self._img1 = np.memmap(self.cache_dir / 'image.uint8.mmap', dtype=np.uint8, mode='r', shape=(self.n_total, 256, 256, 3))
                self._img2 = np.memmap(self.cache_dir / 'image2.uint8.mmap', dtype=np.uint8, mode='r', shape=(self.n_total, 256, 256, 3))

        def __len__(self) -> int:
            return int(self.allowed_indices.shape[0])

        def __getitem__(self, pos: int) -> dict[str, Any]:
            self._ensure_mmap()
            idx = int(self.allowed_indices[pos])
            img1 = torch.from_numpy(np.array(self._img1[idx], copy=True)).permute(2, 0, 1).float().div_(255.0)
            img2 = torch.from_numpy(np.array(self._img2[idx], copy=True)).permute(2, 0, 1).float().div_(255.0)
            state = torch.from_numpy(self.states[idx].copy()).float()
            e_end = int(self.ep_end[idx])
            end = min(e_end, idx + self.chunk_size)
            act_slice = self.actions[idx:end]
            pad_len = self.chunk_size - act_slice.shape[0]
            if pad_len > 0:
                act_chunk = np.concatenate([act_slice, np.repeat(act_slice[-1:], pad_len, axis=0)], axis=0)
                is_pad = np.concatenate([np.zeros(act_slice.shape[0], dtype=bool), np.ones(pad_len, dtype=bool)])
            else:
                act_chunk = act_slice
                is_pad = np.zeros(self.chunk_size, dtype=bool)
            return {
                'observation.images.image': img1,
                'observation.images.image2': img2,
                'observation.state': state,
                'action': torch.from_numpy(act_chunk.copy()).float(),
                'action_is_pad': torch.from_numpy(is_pad),
                'task': self.tasks[int(self.task_idx[idx])],
            }

    class OnManifoldPoolDataset(Dataset):
        def __init__(self, demo_dir: Path, chunk_size: int = 50):
            self.demo_dir = Path(demo_dir).resolve()
            self.chunk_size = int(chunk_size)
            manifest = json.loads((self.demo_dir / 'manifest.json').read_text(encoding='utf-8'))
            validate_onmanifold_manifest(manifest)
            self.pool_name = str(manifest['pool'])
            self.teacher_name = str(manifest['teacher_name'])
            self.manifest_sha = sha256_file(self.demo_dir / 'manifest.json')
            self.episodes: list[dict[str, Any]] = []
            self.index: list[tuple[int, int]] = []

            def _load(meta: dict[str, Any]) -> dict[str, Any]:
                with np.load(self.demo_dir / meta['file']) as arr:
                    return {
                        'image': arr['image'].copy(),
                        'image2': arr['image2'].copy(),
                        'state': arr['state'].copy(),
                        'action': arr['action'].copy(),
                        'task': str(meta['task']),
                    }

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                loaded = list(pool.map(_load, manifest['episodes']))
            for ep in loaded:
                ep_idx = len(self.episodes)
                self.episodes.append(ep)
                for t in range(int(ep['action'].shape[0])):
                    self.index.append((ep_idx, t))

        def __len__(self) -> int:
            return len(self.index)

        def __getitem__(self, pos: int) -> dict[str, Any]:
            ep_idx, t = self.index[pos]
            ep = self.episodes[ep_idx]
            n_t = int(ep['action'].shape[0])
            img1 = torch.from_numpy(ep['image'][t]).permute(2, 0, 1).float().div_(255.0)
            img2 = torch.from_numpy(ep['image2'][t]).permute(2, 0, 1).float().div_(255.0)
            state = torch.from_numpy(ep['state'][t].copy()).float()
            end = min(n_t, t + self.chunk_size)
            act_slice = ep['action'][t:end]
            pad_len = self.chunk_size - act_slice.shape[0]
            if pad_len > 0:
                act_chunk = np.concatenate([act_slice, np.repeat(act_slice[-1:], pad_len, axis=0)], axis=0)
                is_pad = np.concatenate([np.zeros(act_slice.shape[0], dtype=bool), np.ones(pad_len, dtype=bool)])
            else:
                act_chunk = act_slice
                is_pad = np.zeros(self.chunk_size, dtype=bool)
            return {
                'observation.images.image': img1,
                'observation.images.image2': img2,
                'observation.state': state,
                'action': torch.from_numpy(act_chunk.copy()).float(),
                'action_is_pad': torch.from_numpy(is_pad),
                'task': ep['task'],
            }

    def collate(samples: list[dict[str, Any]]) -> dict[str, Any]:
        return {
            'observation.images.image': torch.stack([s['observation.images.image'] for s in samples], dim=0),
            'observation.images.image2': torch.stack([s['observation.images.image2'] for s in samples], dim=0),
            'observation.state': torch.stack([s['observation.state'] for s in samples], dim=0),
            'action': torch.stack([s['action'] for s in samples], dim=0),
            'action_is_pad': torch.stack([s['action_is_pad'] for s in samples], dim=0),
            'task': [s['task'] for s in samples],
        }

    def infinite(loader: DataLoader):
        while True:
            for batch in loader:
                yield batch

    device = torch.device('cuda:0')
    ckpt_dir = Path(args.base_checkpoint).resolve()
    base_weights_sha = sha256_file(ckpt_dir / 'model.safetensors')
    cfg = PreTrainedConfig.from_pretrained(str(ckpt_dir))
    if hasattr(cfg, 'load_vlm_weights'):
        cfg.load_vlm_weights = False
    policy = SmolVLAPolicy.from_pretrained(str(ckpt_dir), config=cfg)
    policy.to(device)
    policy.train()
    patch_sdpa(policy)
    if not args.no_compile:
        policy.model = torch.compile(policy.model)

    preprocessor, postprocessor = make_pre_post_processors(
        policy_cfg=policy.config,
        pretrained_path=str(ckpt_dir),
    )

    chunk_size = int(getattr(policy.config, 'chunk_size', 50))
    mmap_dir = Path(args.mmap_cache_dir).resolve()
    if args.dev_prefix_frames > 0:
        # The original cache interleaves unsealed and reserved episodes. Resolve
        # only allowed labels, and prove chunks cannot cross task boundaries.
        sys.path.insert(0, str(SHARED / 'stage8b-prefix-complete'))
        from prefix_inputs import checked_index
        tasks_json, task_idx_np, ep_end_np, allowed_clean = checked_index(mmap_dir)
        active_clean_tasks = [t for t in tasks_json if t]
    else:
        tasks_json = json.loads((mmap_dir / 'tasks.json').read_text(encoding='utf-8'))
        task_idx_np = np.load(mmap_dir / 'task_idx.npy')
        ep_end_np = np.load(mmap_dir / 'ep_end.npy')
        allowed_clean, _, active_clean_tasks = filter_unsealed_task_indices(tasks_json, task_idx_np)
    clean_ds = IndexedMmapDataset(mmap_dir, allowed_clean, active_clean_tasks, chunk_size=chunk_size)
    g_clean = torch.Generator().manual_seed(args.seed)
    clean_loader = DataLoader(
        clean_ds, batch_size=clean_mb, shuffle=True, drop_last=True, generator=g_clean,
        num_workers=args.num_workers, pin_memory=True, collate_fn=collate,
        persistent_workers=(args.num_workers > 0),
    )
    clean_iter = infinite(clean_loader)

    anchor_ds = None
    anchor_iter = None
    if anchor_mb > 0:
        if int(args.dev_prefix_frames) > 0:
            anchor_indices, dev_ids = filter_dev_prefix_anchor_indices(
                tasks_json, task_idx_np, ep_end_np, int(args.dev_prefix_frames),
            )
        else:
            anchor_indices, dev_ids = filter_dev_clean_anchor_indices(tasks_json, task_idx_np)
        anchor_ds = IndexedMmapDataset(mmap_dir, anchor_indices, [tasks_json[i] for i in dev_ids], chunk_size=chunk_size)
        g_anc = torch.Generator().manual_seed(args.seed + 7)
        anchor_loader = DataLoader(
            anchor_ds, batch_size=anchor_mb, shuffle=True, drop_last=True, generator=g_anc,
            num_workers=1, pin_memory=True, collate_fn=collate, persistent_workers=True,
        )
        anchor_iter = infinite(anchor_loader)

    repair_iters = []
    repair_pool_meta = {}
    for idx_r, (r_dir, r_mb) in enumerate(repair_specs):
        rds = OnManifoldPoolDataset(r_dir, chunk_size=chunk_size)
        gr = torch.Generator().manual_seed(args.seed + 11 + idx_r * 17)
        rloader = DataLoader(
            rds, batch_size=r_mb, shuffle=True, drop_last=True, generator=gr,
            num_workers=2, pin_memory=True, collate_fn=collate, persistent_workers=True,
        )
        repair_iters.append(infinite(rloader))
        repair_pool_meta[rds.pool_name] = dict(
            teacher_name=rds.teacher_name,
            micro_batch=r_mb,
            mix_fraction=round(r_mb / micro_bs, 4),
            episodes=len(rds.episodes),
            frames=len(rds),
            sample_exposures=args.steps * r_mb * grad_accum,
            manifest_sha256=rds.manifest_sha,
        )

    trainable_params = [p for p in policy.parameters() if p.requires_grad]
    n_trainable = sum(p.numel() for p in trainable_params)
    n_total = sum(p.numel() for p in policy.parameters())
    optimizer = torch.optim.AdamW(trainable_params, lr=args.peak_lr, betas=(0.9, 0.95), eps=1e-8, weight_decay=1e-10)

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    resume_file = out_dir / 'resume_state.pt'
    start_step = 0
    history: list[dict[str, Any]] = []
    if args.resume and resume_file.exists():
        st = torch.load(str(resume_file), map_location='cpu', weights_only=False)
        raw_mod = policy.model._orig_mod if hasattr(policy.model, '_orig_mod') else policy.model
        raw_mod.load_state_dict(st['model'])
        optimizer.load_state_dict(st['optimizer'])
        start_step = int(st['step'])
        history = list(st.get('history', []))
        print(f'[{args.arm}] Resumed from step {start_step}/{args.steps}', flush=True)

    sigterm_hit = False

    def _on_sigterm(signum, _frame):
        nonlocal sigterm_hit
        sigterm_hit = True
        print(f'[{args.arm}] Signal {signum} received; checkpointing after current step.', flush=True)

    signal.signal(signal.SIGTERM, _on_sigterm)

    def save_hf_checkpoint(target_dir: Path) -> str:
        target_dir.mkdir(parents=True, exist_ok=True)
        orig = policy.model
        if hasattr(orig, '_orig_mod'):
            policy.model = orig._orig_mod
        try:
            policy.save_pretrained(str(target_dir))
            preprocessor.save_pretrained(str(target_dir))
            postprocessor.save_pretrained(str(target_dir))
        finally:
            policy.model = orig
        return sha256_file(target_dir / 'model.safetensors')

    def save_resume(next_step: int) -> None:
        raw_mod = policy.model._orig_mod if hasattr(policy.model, '_orig_mod') else policy.model
        tmp = out_dir / 'resume_state.pt.tmp'
        torch.save({'step': next_step, 'model': raw_mod.state_dict(), 'optimizer': optimizer.state_dict(), 'history': history}, str(tmp))
        os.replace(tmp, resume_file)

    print(
        f'[{args.arm}] clean={clean_mb} anchor={anchor_mb} repair_pools={list(repair_pool_meta.keys())} '
        f'repair_mb={repair_mb_total} trainable={n_trainable}/{n_total} gpu={torch.cuda.get_device_name()}',
        flush=True,
    )

    t0 = time.perf_counter()
    losses: list[float] = []
    mid_sha = None
    for step in range(start_step, args.steps):
        lr = cosine_lr(step, args.steps, args.warmup_steps, args.peak_lr, args.min_lr)
        for pg in optimizer.param_groups:
            pg['lr'] = lr
        optimizer.zero_grad(set_to_none=True)
        step_loss = 0.0
        for _ in range(grad_accum):
            parts = [next(clean_iter)]
            if anchor_iter is not None:
                parts.append(next(anchor_iter))
            for r_it in repair_iters:
                parts.append(next(r_it))
            raw_batch = {
                'observation.images.image': torch.cat([p['observation.images.image'] for p in parts], dim=0),
                'observation.images.image2': torch.cat([p['observation.images.image2'] for p in parts], dim=0),
                'observation.state': torch.cat([p['observation.state'] for p in parts], dim=0),
                'action': torch.cat([p['action'] for p in parts], dim=0),
                'action_is_pad': torch.cat([p['action_is_pad'] for p in parts], dim=0),
                'task': sum((p['task'] for p in parts), []),
            }
            batch = preprocessor(raw_batch)
            if 'action_is_pad' in raw_batch and 'actions_id_pad' not in batch:
                batch['actions_id_pad'] = raw_batch['action_is_pad'].to(device)
            with torch.amp.autocast('cuda', dtype=torch.bfloat16):
                loss, _ = policy.forward(batch)
                scaled = loss / float(grad_accum)
            scaled.backward()
            step_loss += float(loss.detach().item()) / float(grad_accum)

        gnorm = float(torch.nn.utils.clip_grad_norm_(trainable_params, 10.0).item())
        optimizer.step()
        losses.append(step_loss)

        cur = step + 1
        if cur % args.log_every == 0 or step == start_step or cur == args.steps:
            elapsed = time.perf_counter() - t0
            mloss = float(np.mean(losses))
            losses.clear()
            sps = max(1, cur - start_step) / max(elapsed, 1e-6)
            eta = (args.steps - cur) / max(sps, 1e-6) / 60.0
            rec = dict(step=cur, loss=round(mloss, 5), lr=round(lr, 8), grad_norm=round(gnorm, 4), elapsed_s=round(elapsed, 1))
            history.append(rec)
            print(f'[{args.arm}] step={cur:4d}/{args.steps} loss={mloss:.5f} lr={lr:.2e} gn={gnorm:.2f} {sps:.2f}it/s ETA={eta:.1f}m', flush=True)

        if args.save_mid_step > 0 and cur == args.save_mid_step and cur < args.steps:
            mid_sha = save_hf_checkpoint(out_dir / f'step_{cur}')
            save_resume(cur)

        if sigterm_hit and cur < args.steps:
            save_resume(cur)
            return 143

    final_sha = save_hf_checkpoint(out_dir / 'final')
    if resume_file.exists():
        resume_file.unlink()

    summary = dict(
        schema='stage8-onmanifold-train-summary-v1',
        arm=args.arm,
        backbone='lerobot/smolvla_libero',
        action_source=ACTION_SOURCE_TAG,
        base_weights_sha256=base_weights_sha,
        final_weights_sha256=final_sha,
        mid_weights_sha256=mid_sha,
        gpu_name=torch.cuda.get_device_name(),
        sealed_holdout_excluded=True,
        sealed_prompt_strings_present=False,
        expert_only=False,
        clean_replay_tasks=len(clean_ds.active_tasks),
        clean_replay_frames=len(clean_ds),
        dev_anchor_frames=len(anchor_ds) if anchor_ds is not None else 0,
        dev_prefix_frames=int(args.dev_prefix_frames),
        repair_pools=repair_pool_meta,
        steps=args.steps,
        global_batch_size=args.global_batch_size,
        clean_micro_batch=clean_mb,
        dev_anchor_micro_batch=anchor_mb,
        repair_micro_batch_total=repair_mb_total,
        repair_mix_fraction=round(repair_mb_total / micro_bs, 4),
        sample_exposures_total=args.steps * args.global_batch_size,
        sample_exposures_repair=args.steps * repair_mb_total * grad_accum,
        peak_lr=args.peak_lr,
        min_lr=args.min_lr,
        warmup_steps=args.warmup_steps,
        seed=args.seed,
        trainable_params=n_trainable,
        total_params=n_total,
        elapsed_s=round(time.perf_counter() - t0, 2),
        final_loss=history[-1]['loss'] if history else None,
        history=history,
    )
    (out_dir / 'train_summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(f'[{args.arm}] DONE in {summary["elapsed_s"]}s final_loss={summary["final_loss"]} sha={final_sha[:12]}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
