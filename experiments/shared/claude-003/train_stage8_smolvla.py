"""Equal-budget, clean-safe SmolVLA Stage 8 repair trainer (claude-003).

Enforces strict data isolation:
- Clean replay excludes the 3 sealed libero_object holdout tasks (orange_juice, salad_dressing,
  tomato_sauce), sampling exclusively from the remaining 37 unsealed official LIBERO tasks.
- Repair demos must originate strictly from dev tasks 0-2 (asserted from manifest.json).
- Identical compute budget across all 4 trained arms:
    steps=2000, global_batch_size=64 (micro_batch=16 x grad_accum=4),
    peak_lr=1.5e-5 -> min_lr=1.5e-6, warmup=200, seed=60300.
  R0_ctrl uses 16 clean + 0 repair; R1/R2/R3 use 14 clean + 2 repair (87.5% / 12.5%).
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import os
from pathlib import Path
import random
import signal
import time
import types
from typing import Any

import numpy as np

DEV_TASKS = (0, 1, 2)
DEV_SOURCE_TASKS = frozenset({
    'pick_up_the_alphabet_soup_and_place_it_in_the_basket',
    'pick_up_the_bbq_sauce_and_place_it_in_the_basket',
    'pick_up_the_butter_and_place_it_in_the_basket',
})
SEALED_SOURCE_TASKS = frozenset({
    'pick_up_the_orange_juice_and_place_it_in_the_basket',
    'pick_up_the_salad_dressing_and_place_it_in_the_basket',
    'pick_up_the_tomato_sauce_and_place_it_in_the_basket',
})
SEALED_TASK_STRINGS = frozenset({
    'pick up the orange juice and place it in the basket',
    'pick up the salad dressing and place it in the basket',
    'pick up the tomato sauce and place it in the basket',
})
ARM_CHOICES = ('R0_ctrl', 'R1_cf_lang', 'R2_swap_ground', 'R3_drop_recov')


def filter_unsealed_task_indices(tasks: list[str], task_idx: np.ndarray) -> tuple[np.ndarray, list[int], list[str]]:
    """Return frame indices belonging strictly to the 37 unsealed LIBERO tasks."""
    sealed_ids = [i for i, t in enumerate(tasks) if t.strip().lower() in SEALED_TASK_STRINGS]
    if len(sealed_ids) != 3:
        raise ValueError(f'Expected exactly 3 sealed holdout tasks in mmap tasks.json, found {len(sealed_ids)}: {sealed_ids}')
    mask = ~np.isin(task_idx, np.asarray(sealed_ids, dtype=task_idx.dtype))
    allowed_indices = np.nonzero(mask)[0].astype(np.int64)
    active_names = [t for i, t in enumerate(tasks) if i not in sealed_ids]
    return allowed_indices, sealed_ids, active_names


def validate_repair_manifest(manifest: dict[str, Any]) -> None:
    if manifest.get('sealed_holdout_touched') is not False:
        raise ValueError('Repair manifest does not certify sealed_holdout_touched=False')
    if manifest.get('diagnostic_tasks_touched') is not False:
        raise ValueError('Repair manifest does not certify diagnostic_tasks_touched=False')
    eps = manifest.get('episodes', [])
    if not eps:
        raise ValueError('Repair manifest has zero episodes')
    for ep in eps:
        tid = int(ep['task_id'])
        if tid not in DEV_TASKS:
            raise ValueError(f'Non-dev task_id={tid} found in repair manifest')
        src_task = str(ep.get('source_task', '')).strip()
        if src_task in SEALED_SOURCE_TASKS or src_task not in DEV_SOURCE_TASKS:
            raise ValueError(f'Non-dev source_task={src_task!r} leaked into repair manifest')


def cosine_lr(step: int, total_steps: int, warmup_steps: int, peak_lr: float, min_lr: float) -> float:
    if step < warmup_steps:
        return peak_lr * float(step + 1) / float(max(1, warmup_steps))
    progress = min(1.0, float(step - warmup_steps) / float(max(1, total_steps - warmup_steps)))
    return min_lr + 0.5 * (peak_lr - min_lr) * (1.0 + math.cos(math.pi * progress))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(8 << 20), b''):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description='Stage 8 clean-safe equal-budget SmolVLA trainer.')
    parser.add_argument('--arm', required=True, choices=ARM_CHOICES)
    parser.add_argument('--base-checkpoint', required=True)
    parser.add_argument('--mmap-cache-dir', required=True)
    parser.add_argument('--repair-demo-dir', default='')
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--steps', type=int, default=2000)
    parser.add_argument('--global-batch-size', type=int, default=64)
    parser.add_argument('--clean-micro-batch', type=int, default=14)
    parser.add_argument('--repair-micro-batch', type=int, default=2)
    parser.add_argument('--peak-lr', type=float, default=1.5e-5)
    parser.add_argument('--min-lr', type=float, default=1.5e-6)
    parser.add_argument('--warmup-steps', type=int, default=200)
    parser.add_argument('--seed', type=int, default=60300)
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

    if args.arm == 'R0_ctrl':
        clean_mb = args.clean_micro_batch + args.repair_micro_batch
        repair_mb = 0
    else:
        if not args.repair_demo_dir:
            raise ValueError(f'--repair-demo-dir is required for {args.arm}')
        clean_mb = args.clean_micro_batch
        repair_mb = args.repair_micro_batch
        assert repair_mb > 0 and clean_mb > 0

    micro_bs = clean_mb + repair_mb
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

    class UnsealedCleanMmapDataset(Dataset):
        def __init__(self, cache_dir: Path, chunk_size: int = 50):
            self.cache_dir = Path(cache_dir)
            self.chunk_size = int(chunk_size)
            self.states = np.load(self.cache_dir / 'states.npy')
            self.actions = np.load(self.cache_dir / 'actions.npy')
            self.task_idx = np.load(self.cache_dir / 'task_idx.npy')
            self.ep_end = np.load(self.cache_dir / 'ep_end.npy')
            self.tasks: list[str] = json.loads((self.cache_dir / 'tasks.json').read_text(encoding='utf-8'))
            self.n_total = int(self.states.shape[0])
            self.allowed_indices, self.sealed_ids, self.active_tasks = filter_unsealed_task_indices(self.tasks, self.task_idx)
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

    class DevRepairNPZDataset(Dataset):
        def __init__(self, demo_dir: Path, chunk_size: int = 50):
            self.demo_dir = Path(demo_dir)
            self.chunk_size = int(chunk_size)
            manifest = json.loads((self.demo_dir / 'manifest.json').read_text(encoding='utf-8'))
            validate_repair_manifest(manifest)
            self.manifest_sha256 = sha256_file(self.demo_dir / 'manifest.json')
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
            for ep_idx, ep in enumerate(loaded):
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
    clean_ds = UnsealedCleanMmapDataset(Path(args.mmap_cache_dir).resolve(), chunk_size=chunk_size)
    g_clean = torch.Generator().manual_seed(args.seed)
    clean_loader = DataLoader(
        clean_ds, batch_size=clean_mb, shuffle=True, drop_last=True, generator=g_clean,
        num_workers=args.num_workers, pin_memory=True, collate_fn=collate,
        persistent_workers=(args.num_workers > 0),
    )
    clean_iter = infinite(clean_loader)

    repair_ds = None
    repair_iter = None
    if repair_mb > 0:
        repair_ds = DevRepairNPZDataset(Path(args.repair_demo_dir).resolve(), chunk_size=chunk_size)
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
        f'[{args.arm}] clean_frames={len(clean_ds)} (37 unsealed tasks) '
        f'repair_frames={len(repair_ds) if repair_ds is not None else 0} '
        f'mix={clean_mb}/{repair_mb} B_global={args.global_batch_size} steps={args.steps} '
        f'trainable={n_trainable}/{n_total} gpu={torch.cuda.get_device_name()}',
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
            bc = next(clean_iter)
            if repair_iter is not None:
                br = next(repair_iter)
                raw_batch = {
                    'observation.images.image': torch.cat([bc['observation.images.image'], br['observation.images.image']], dim=0),
                    'observation.images.image2': torch.cat([bc['observation.images.image2'], br['observation.images.image2']], dim=0),
                    'observation.state': torch.cat([bc['observation.state'], br['observation.state']], dim=0),
                    'action': torch.cat([bc['action'], br['action']], dim=0),
                    'action_is_pad': torch.cat([bc['action_is_pad'], br['action_is_pad']], dim=0),
                    'task': bc['task'] + br['task'],
                }
            else:
                raw_batch = bc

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
        'schema': 'claude-003-train-summary-v1',
        'arm': args.arm,
        'backbone': 'lerobot/smolvla_libero',
        'base_weights_sha256': base_weights_sha,
        'final_weights_sha256': final_sha,
        'mid_weights_sha256': mid_sha,
        'gpu_name': torch.cuda.get_device_name(),
        'sealed_holdout_excluded': True,
        'clean_replay_tasks': len(clean_ds.active_tasks),
        'clean_replay_frames': len(clean_ds),
        'repair_episodes': len(repair_ds.episodes) if repair_ds is not None else 0,
        'repair_frames': len(repair_ds) if repair_ds is not None else 0,
        'repair_manifest_sha256': repair_ds.manifest_sha256 if repair_ds is not None else None,
        'steps': args.steps,
        'global_batch_size': args.global_batch_size,
        'clean_micro_batch': clean_mb,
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
