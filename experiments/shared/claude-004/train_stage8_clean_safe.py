"""Clean-safe, modality-aligned & expert-isolated SmolVLA Stage 8 trainer (claude-004).

Supports the 4 preregistered controlled ablation arms:
- C1_swap_trim_6p25:   full FT (402.7M), micro-batch = 14 clean37 + 1 dev0..2 human anchor + 1 D_swap_trim
- C2_drop_full_6p25:   full FT (402.7M), micro-batch = 14 clean37 + 1 dev0..2 human anchor + 1 D_full_drop_trim
- C3_joint_full_6p25:  full FT (402.7M), micro-batch = 14 clean37 + 1 dev0..2 human anchor + 1 (D_swap_trim + D_full_drop_trim)
- C4_joint_expert_12p5: expert-only FT (99.85M: lm_expert + action_*_proj/time_mlp; VLM & state_proj frozen),
                       micro-batch = 13 clean37 + 1 dev0..2 human anchor + 2 (D_swap_trim + D_full_drop_trim)

Strict data isolation:
- Clean replay excludes the 3 sealed libero_object holdout tasks (orange_juice, salad_dressing, tomato_sauce).
- Dev human clean anchor samples exclusively from official dev tasks 0-2 (alphabet_soup, bbq_sauce, butter).
- Repair manifests must certify sealed_holdout_touched=False, diagnostic_tasks_touched=False,
  sealed_prompt_strings_present=False, and strictly dev source_task & prompt strings.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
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

from collect_clean_safe_demos import is_sealed_prompt_or_target  # noqa: E402
from train_stage8_smolvla import (  # noqa: E402
    DEV_SOURCE_TASKS,
    DEV_TASKS,
    SEALED_SOURCE_TASKS,
    SEALED_TASK_STRINGS,
    cosine_lr,
    filter_unsealed_task_indices,
    sha256_file,
)

DEV_CLEAN_TASK_STRINGS = frozenset({
    'pick up the alphabet soup and place it in the basket',
    'pick up the bbq sauce and place it in the basket',
    'pick up the butter and place it in the basket',
})

ARM_CHOICES = (
    'C1_swap_trim_6p25',
    'C2_drop_full_6p25',
    'C3_joint_full_6p25',
    'C4_joint_expert_12p5',
)

EXPERT_TRAINABLE_PREFIXES = (
    'model.vlm_with_expert.lm_expert.',
    'model.action_in_proj.',
    'model.action_out_proj.',
    'model.action_time_mlp_in.',
    'model.action_time_mlp_out.',
)


def filter_dev_clean_anchor_indices(tasks: list[str], task_idx: np.ndarray) -> tuple[np.ndarray, list[int]]:
    """Return mmap frame indices belonging strictly to the 3 official dev libero_object tasks (0-2)."""
    dev_ids = [i for i, t in enumerate(tasks) if t.strip().lower() in DEV_CLEAN_TASK_STRINGS]
    if len(dev_ids) != 3:
        raise ValueError(f'Expected exactly 3 dev tasks in mmap tasks.json, found {len(dev_ids)}: {dev_ids}')
    for did in dev_ids:
        if tasks[did].strip().lower() in SEALED_TASK_STRINGS:
            raise ValueError('Sealed task leaked into dev clean anchor')
    mask = np.isin(task_idx, np.asarray(dev_ids, dtype=task_idx.dtype))
    indices = np.nonzero(mask)[0].astype(np.int64)
    return indices, dev_ids


def validate_clean_safe_manifest(manifest: dict[str, Any]) -> None:
    if manifest.get('sealed_holdout_touched') is not False:
        raise ValueError('Manifest does not certify sealed_holdout_touched=False')
    if manifest.get('diagnostic_tasks_touched') is not False:
        raise ValueError('Manifest does not certify diagnostic_tasks_touched=False')
    if manifest.get('sealed_prompt_strings_present') is not False:
        raise ValueError('Manifest does not certify sealed_prompt_strings_present=False')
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
            raise ValueError(f'Sealed holdout prompt or target leaked into manifest: {ep}')


def is_expert_parameter_name(param_name: str) -> bool:
    return any(param_name.startswith(pref) for pref in EXPERT_TRAINABLE_PREFIXES)


def apply_expert_only_freeze(named_parameters) -> tuple[int, int]:
    """Freeze VLM backbone and state_proj; leave only Flow Matching Action Expert trainable."""
    kept = 0
    frozen = 0
    for name, p in named_parameters:
        if is_expert_parameter_name(name):
            p.requires_grad = True
            kept += p.numel()
        else:
            p.requires_grad = False
            frozen += p.numel()
    if kept == 0:
        raise RuntimeError('Expert-only freeze matched 0 parameters!')
    return kept, frozen


def main() -> int:
    parser = argparse.ArgumentParser(description='Stage 8 claude-004 clean-safe SmolVLA trainer.')
    parser.add_argument('--arm', required=True, choices=ARM_CHOICES)
    parser.add_argument('--base-checkpoint', required=True)
    parser.add_argument('--mmap-cache-dir', required=True)
    parser.add_argument('--repair-demo-dirs', nargs='+', required=True)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--steps', type=int, default=2000)
    parser.add_argument('--global-batch-size', type=int, default=64)
    parser.add_argument('--clean-micro-batch', type=int, default=14)
    parser.add_argument('--dev-anchor-micro-batch', type=int, default=1)
    parser.add_argument('--repair-micro-batch', type=int, default=1)
    parser.add_argument('--expert-only', action='store_true')
    parser.add_argument('--peak-lr', type=float, default=1.5e-5)
    parser.add_argument('--min-lr', type=float, default=1.5e-6)
    parser.add_argument('--warmup-steps', type=int, default=200)
    parser.add_argument('--seed', type=int, default=60400)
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

    clean_mb = int(args.clean_micro_batch)
    anchor_mb = int(args.dev_anchor_micro_batch)
    repair_mb = int(args.repair_micro_batch)
    assert clean_mb > 0 and anchor_mb >= 0 and repair_mb > 0
    micro_bs = clean_mb + anchor_mb + repair_mb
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
            self.states = np.load(self.cache_dir / 'states.npy')
            self.actions = np.load(self.cache_dir / 'actions.npy')
            self.task_idx = np.load(self.cache_dir / 'task_idx.npy')
            self.ep_end = np.load(self.cache_dir / 'ep_end.npy')
            self.tasks: list[str] = json.loads((self.cache_dir / 'tasks.json').read_text(encoding='utf-8'))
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

    class MultiPoolRepairDataset(Dataset):
        def __init__(self, demo_dirs: list[Path], chunk_size: int = 50):
            self.chunk_size = int(chunk_size)
            self.episodes: list[dict[str, Any]] = []
            self.index: list[tuple[int, int]] = []
            self.manifest_shas: dict[str, str] = {}

            for ddir in demo_dirs:
                ddir = Path(ddir)
                manifest = json.loads((ddir / 'manifest.json').read_text(encoding='utf-8'))
                validate_clean_safe_manifest(manifest)
                self.manifest_shas[ddir.name] = sha256_file(ddir / 'manifest.json')

                def _load(meta: dict[str, Any], base: Path = ddir) -> dict[str, Any]:
                    with np.load(base / meta['file']) as arr:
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
    if args.expert_only:
        apply_expert_only_freeze(policy.named_parameters())
    patch_sdpa(policy)
    if not args.no_compile:
        policy.model = torch.compile(policy.model)

    preprocessor, postprocessor = make_pre_post_processors(
        policy_cfg=policy.config,
        pretrained_path=str(ckpt_dir),
    )

    chunk_size = int(getattr(policy.config, 'chunk_size', 50))
    mmap_dir = Path(args.mmap_cache_dir).resolve()
    tasks_json = json.loads((mmap_dir / 'tasks.json').read_text(encoding='utf-8'))
    task_idx_np = np.load(mmap_dir / 'task_idx.npy')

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
        anchor_indices, dev_ids = filter_dev_clean_anchor_indices(tasks_json, task_idx_np)
        anchor_ds = IndexedMmapDataset(mmap_dir, anchor_indices, [tasks_json[i] for i in dev_ids], chunk_size=chunk_size)
        g_anc = torch.Generator().manual_seed(args.seed + 7)
        anchor_loader = DataLoader(
            anchor_ds, batch_size=anchor_mb, shuffle=True, drop_last=True, generator=g_anc,
            num_workers=1, pin_memory=True, collate_fn=collate, persistent_workers=True,
        )
        anchor_iter = infinite(anchor_loader)

    repair_ds = MultiPoolRepairDataset([Path(p).resolve() for p in args.repair_demo_dirs], chunk_size=chunk_size)
    g_rep = torch.Generator().manual_seed(args.seed + 1)
    repair_loader = DataLoader(
        repair_ds, batch_size=repair_mb, shuffle=True, drop_last=True, generator=g_rep,
        num_workers=2, pin_memory=True, collate_fn=collate, persistent_workers=True,
    )
    repair_iter = infinite(repair_loader)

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
        f'[{args.arm}] clean_frames={len(clean_ds)} anchor_frames={len(anchor_ds) if anchor_ds else 0} '
        f'repair_frames={len(repair_ds)} mix={clean_mb}/{anchor_mb}/{repair_mb} '
        f'expert_only={args.expert_only} trainable={n_trainable}/{n_total} gpu={torch.cuda.get_device_name()}',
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
            parts.append(next(repair_iter))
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

    summary = {
        'schema': 'claude-004-train-summary-v1',
        'arm': args.arm,
        'backbone': 'lerobot/smolvla_libero',
        'base_weights_sha256': base_weights_sha,
        'final_weights_sha256': final_sha,
        'mid_weights_sha256': mid_sha,
        'gpu_name': torch.cuda.get_device_name(),
        'sealed_holdout_excluded': True,
        'sealed_prompt_strings_present': False,
        'expert_only': bool(args.expert_only),
        'clean_replay_tasks': len(clean_ds.active_tasks),
        'clean_replay_frames': len(clean_ds),
        'dev_anchor_frames': len(anchor_ds) if anchor_ds is not None else 0,
        'repair_episodes': len(repair_ds.episodes),
        'repair_frames': len(repair_ds),
        'repair_manifest_sha256': repair_ds.manifest_shas,
        'steps': args.steps,
        'global_batch_size': args.global_batch_size,
        'clean_micro_batch': clean_mb,
        'dev_anchor_micro_batch': anchor_mb,
        'repair_micro_batch': repair_mb,
        'repair_mix_fraction': round(repair_mb / micro_bs, 4),
        'sample_exposures_total': args.steps * args.global_batch_size,
        'sample_exposures_repair': args.steps * repair_mb * grad_accum,
        'peak_lr': args.peak_lr,
        'min_lr': args.min_lr,
        'warmup_steps': args.warmup_steps,
        'seed': args.seed,
        'trainable_params': n_trainable,
        'total_params': n_total,
        'elapsed_s': round(time.perf_counter() - t0, 2),
        'final_loss': history[-1]['loss'] if history else None,
        'history': history,
    }
    (out_dir / 'train_summary.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8')
    print(f'[{args.arm}] DONE in {summary["elapsed_s"]}s final_loss={summary["final_loss"]} sha={final_sha[:12]}', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
