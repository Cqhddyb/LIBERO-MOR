"""One authorized A0 rotation. Only the loss time mask and sample schedule differ from 152."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import sys
from time import monotonic
from unittest.mock import patch

from contract255 import (WINDOW, design, digest, expected, identity, lengths, p, pilot, positions,
                         read, require, verify_gate, verify_gates, verify_training)
import train152 as old
from factor_data import digest_file


class Prefix:
    """Use the native 50-step training inputs, including future noisy actions. Do not slice them."""
    def __init__(self, ds):
        self.ds, self.keys = ds, ds.keys

    def batch(self, indices, pre):
        import torch
        batch = self.ds.batch(indices,pre)
        mask = batch['actions_id_pad']
        times = torch.arange(p.CHUNK,device=mask.device)[None,:]
        offsets = torch.tensor([t for _,t in indices],device=mask.device)[:,None]
        require(mask.dtype == torch.bool and torch.equal(mask, offsets+times >= 235), 'padding before prefix')
        batch['actions_id_pad'] = mask | (times >= WINDOW)
        require(torch.equal((~batch['actions_id_pad']).sum(1),torch.tensor(lengths(indices),device=mask.device)),
                'prefix padding')
        return batch


def check_grad(grad,indices,accum):
    """Read dL/d(per-time, per-dimension error) before the native reduction, not dL/d(parameters)."""
    import torch
    require(tuple(grad.shape) == (p.MICRO, p.CHUNK, 32) and grad.is_floating_point(), 'loss gradient shape')
    keep = grad != 0
    steps = torch.arange(p.CHUNK,device=grad.device)[None,:]
    valid = steps < torch.tensor(lengths(indices),device=grad.device)[:,None]
    require(torch.equal(keep, valid[:,:,None].expand_as(grad)), 'wrong slots receive gradients')
    scale = 1/(p.MICRO*WINDOW*32*accum)
    require(torch.allclose(grad.float(),keep.float()*scale,rtol=0.005,atol=0.), 'wrong time reduction')
    return keep[:,:,0].sum(1).cpu().tolist()


def backward(policy,ds,indices,pre,noise,times,offset,tokens,accum):
    raw = policy.model.forward
    seen = []
    def observe(*args, **kwargs):
        terms = raw(*args, **kwargs)
        def capture(gradient):
            seen.extend(check_grad(gradient,indices,accum))
        terms.register_hook(capture)
        return terms
    with patch.object(policy.model, 'forward', observe):
        loss, views = old.checked_loss(policy,Prefix(ds),indices,pre,noise,times,offset,tokens)
        scaled = loss*(p.CHUNK/WINDOW)
        (scaled/accum).backward()
    require(seen == lengths(indices), 'missing or duplicate gradient record')
    return float(scaled.detach()), views, seen


def witness(stream,observed):
    signed = expected(stream)
    require(digest(observed) == signed['mask'] and sum(observed) == signed['time_slots'], 'unobserved loss slots')
    return signed


def clip(params):
    import torch
    value = float(torch.nn.utils.clip_grad_norm_(params,10.,error_if_nonfinite=True))
    require(p.numbers([value],1) and value > 0, 'invalid backward pass')
    return value


def gate(policy,ds,h,pre):
    tokens,indices = {},pilot(h)
    p.net.seed_all(p.SEED)
    noise = policy.model.sample_noise((p.MICRO,p.CHUNK,32),'cuda')
    times = policy.model.sample_time(p.MICRO,'cuda')
    loss, views, seen = backward(policy,ds,indices,pre,noise,times,0,tokens,1)
    doc = dict(identity=identity(h), draws=indices, inputs=p.ARM_PINS[h], views=views, updates=0,
               loss=loss,norm=clip(policy.parameters()),token_pins=tokens,gradients=witness(indices,seen))
    print('gate',h,verify_gate(doc,h),flush=True)
    return doc


def train(policy,ds,h,pre,g,out):
    import torch
    params = [param for param in policy.parameters() if param.requires_grad]
    require(all(param.dtype == torch.float32 for param in params), 'optimizer precision')
    opt = torch.optim.AdamW(params,lr=p.rate(1),betas=(.9,.95),eps=1e-8,weight_decay=1e-10)
    initial = old.fit(policy,ds,h,pre)  # Unmodified, full-block, controlled noise.
    p.net.seed_all(p.SEED)
    stream = positions(h)
    first = {j:[a,b] for j,a,b in p.expected_views(h,stream)}
    used,observed,views,history = [],[],[],[]
    rng,tokens = sha256(),{}
    begin = monotonic()
    for step in range(1,p.STEPS+1):
        opt.param_groups[0]['lr'] = rate = p.rate(step)
        opt.zero_grad(set_to_none=True)
        mean = 0.
        for _ in range(p.ACCUM):
            j = len(used)
            batch = stream[j:j+p.MICRO]
            noise = policy.model.sample_noise((p.MICRO,p.CHUNK,32),'cuda')
            times = policy.model.sample_time(p.MICRO,'cuda')
            rng.update(noise.cpu().numpy().tobytes())
            rng.update(times.cpu().numpy().tobytes())
            loss,rgb,seen = backward(policy,ds,batch,pre,noise,times,j,tokens,p.ACCUM)
            require(p.numbers([loss],1) and tokens == g['token_pins'] and
                    all(first[k] == [a,b] for k,a,b in rgb), 'input witness')
            mean += loss/p.ACCUM
            used.extend(batch)
            observed.extend(seen)
            views.extend(rgb)
        norm = clip(params)
        opt.step()
        history.append([step,mean,norm,rate])
        if step == 1 or step%25 == 0:
            print('step',step,round(monotonic()-begin,2),len(views),sum(observed),flush=True)
    require(used == stream, 'schedule differs')
    doc = dict(identity=identity(h), inputs=p.ARM_PINS[h], gate=verify_gate(g,h), updates=step,
               gradients=witness(used,observed),noise=rng.hexdigest(),snapshot=old.checkpoint(policy,out,step),
               initial_fit=initial, final_fit=old.fit(policy,ds,h,pre), views=views, token_pins=tokens,
               history_digest=digest(history))
    print('trained',h,verify_training(doc,h,g),flush=True)
    p.write(out/'history.json',history)
    p.write(out/'sampled.json',dict(draws=used,valid_lengths=observed))
    return doc


def execute(a):
    require(__debug__ and a.out.is_absolute() and not a.out.exists(), 'unique run directory')
    h = a.held
    run = identity(h)
    if a.train:
        require(p.pins_ok(a.pin), 'need a separate commitment for training')
        gates = read(a.out.parent/'accepted-gates.json')
        require(verify_gates(gates) == a.pin and digest(gates[h]) == digest(read(a.out.parent/f'gate{h}'/'complete.json')),
                'missing zero-update evidence')
    else:
        require(a.pin is None, 'unexpected pilot argument')
    a.out.mkdir()
    p.write(a.out/'attempt.json',dict(run=run,train=a.train,authority=a.pin))
    p.net.seed_all(p.SEED)
    ds = old.Selected(a.root.resolve(strict=True),h)
    policy,pre,_ = p.net.load(a.base.resolve(strict=True))
    policy.float()
    p.net.sdpa(policy)
    p.net.install(policy,'A0')
    policy.train()
    require(not {'mujoco','oracle','audit'}.intersection(sys.modules), 'simulation process contamination')
    doc = train(policy,ds,h,pre,gates[h],a.out) if a.train else gate(policy,ds,h,pre)
    p.write(a.out/'complete.json',doc)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('root','base','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--held',type=int,choices=range(3),required=True)
    ap.add_argument('--train',action='store_true')
    ap.add_argument('--pin')
    execute(ap.parse_args())
