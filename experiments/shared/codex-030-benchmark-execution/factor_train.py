"""One preassigned dev-only run. No validation access, resumption, or best-checkpoint choice."""
from __future__ import annotations

import argparse
from hashlib import sha256
import math
from pathlib import Path
import time

from dev_corpus import digest_file
from dev_home import require
from factor_data import Dataset, write
from factor_model import BACKBONE, counts, install, load, sdpa, seed_all
from factor_spec import ACCUM, ARMS, BUDGETS, CHUNK, MICRO, SEEDS, batch_schedule, learning_rate, schedule_digest


def control_ids(keys):
    """Registered two source groups per task, both requested objects, t=0."""
    ids = []
    for t in range(3):
        order = sorted(range(20,40), key=lambda i: (sha256(f'dev-layout-v1:{t}:{i}'.encode()).hexdigest(), i))
        for i in (order[0], order[-1]):
            ids.extend((j, 0) for j, k in enumerate(keys) if k[:2] == (t, i))
    require(len(set(ids)) == len(ids) == 12, 'Control grid')
    return ids


def fit_loss(policy, ds, pre):
    """Fixed inputs, noise and flow time. No changes to the training RNG streams."""
    import torch
    ids = control_ids(ds.keys)
    policy.eval()
    values = []
    with torch.no_grad(), torch.random.fork_rng(devices=[0]):
        torch.manual_seed(60705)
        for j in range(0, len(ids), 4):
            batch = ds.batch(ids[j:j+4], pre)
            noise = policy.model.sample_noise((4, CHUNK, 32), 'cuda')
            times = torch.full((4,), .5, device='cuda')
            with torch.amp.autocast('cuda', dtype=torch.bfloat16):
                losses, _ = policy.forward(batch, noise=noise, time=times, reduction='none')
            values.extend(losses.detach().float().cpu().tolist())
    policy.train()
    require(len(values) == 12 and all(math.isfinite(v) for v in values), 'Control loss')
    return values


def checkpoint(policy, root, step):
    from safetensors.torch import save_model
    file = root / f'weights-{step}.safetensors'
    require(not file.exists(), 'Refusing overwrite')
    save_model(policy, str(file))
    return digest_file(file)


def train(args):
    import torch
    require(args.arm in ARMS and args.seed in SEEDS and not args.out.exists(), 'Unregistered run')
    args.out.mkdir(parents=True, exist_ok=False)
    seed_all(args.seed)
    ds = Dataset(args.root, args.report, args.arm[2:], args.pin)
    policy, pre, _ = load(args.base)
    policy.float()
    sdpa(policy)
    install(policy, args.arm[:2])
    policy.train()
    params = [p for p in policy.parameters() if p.requires_grad]
    require(all(p.dtype == torch.float32 for p in params), 'Optimizer precision')
    optimizer = torch.optim.AdamW(params, lr=learning_rate(1), betas=(.9,.95), eps=1e-8, weight_decay=1e-10)
    log = dict(schema='dev-factor-training-v1', seed=args.seed, arm=args.arm, corpus=args.pin,
               backbone=BACKBONE['model.safetensors'], parameter_counts=list(counts(policy)),
               initial_fit=fit_loss(policy, ds, pre), snapshots=[], validation_evaluated=False)
    write(args.out / 'start.json', log)
    seed_all(args.seed)
    stream = iter(batch_schedule(args.seed))
    schedule = sha256()
    stochastic = sha256()
    history = []
    start = time.perf_counter()
    print('start', args.arm, args.seed, counts(policy), flush=True)
    for step in range(1, BUDGETS[-1]+1):
        rate = learning_rate(step)
        optimizer.param_groups[0]['lr'] = rate
        optimizer.zero_grad(set_to_none=True)
        mean = 0.
        for _ in range(ACCUM):
            indices = next(stream)
            schedule.update(b''.join(bytes(v) for v in indices))
            batch = ds.batch(indices, pre)
            noise = policy.model.sample_noise((MICRO, CHUNK, 32), 'cuda')
            times = policy.model.sample_time(MICRO, 'cuda')
            stochastic.update(noise.cpu().numpy().tobytes())
            stochastic.update(times.cpu().numpy().tobytes())
            with torch.amp.autocast('cuda', dtype=torch.bfloat16):
                loss, _ = policy.forward(batch, noise=noise, time=times)
                scaled = loss / ACCUM
            scaled.backward()
            mean += float(scaled.detach())
        norm = float(torch.nn.utils.clip_grad_norm_(params, 10., error_if_nonfinite=True))
        require(math.isfinite(mean) and math.isfinite(norm), 'Nonfinite update')
        optimizer.step()
        history.append([step, mean, norm, rate])
        if step == 1 or step % 25 == 0:
            print('step', step, 'loss', round(mean,6), 'norm', round(norm,4),
                  'seconds', round(time.perf_counter()-start,2), flush=True)
        if step in BUDGETS:
            require(schedule.hexdigest() == schedule_digest(args.seed, step), 'Wrong training exposures')
            ckpt = checkpoint(policy, args.out, step)
            info = dict(step=step, fit=fit_loss(policy, ds, pre), exposures=step*MICRO*ACCUM,
                        weights=ckpt, schedule=schedule.hexdigest(), noise=stochastic.hexdigest())
            log['snapshots'].append(info)
            write(args.out / f'checkpoint-{step}.json', dict(log, history=history))
            print('saved', step, ckpt, flush=True)
    require(next(stream, None) is None, 'Unconsumed batches')
    write(args.out / 'complete.json', dict(log, elapsed_s=round(time.perf_counter()-start, 2), history=history,
                                            peak_allocated=int(torch.cuda.max_memory_allocated())))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('root','report','out','base'):
        p.add_argument('--'+key, required=True, type=Path)
    p.add_argument('--pin', required=True)
    p.add_argument('--arm', choices=ARMS, required=True)
    p.add_argument('--seed', choices=SEEDS, type=int, required=True)
    train(p.parse_args())
