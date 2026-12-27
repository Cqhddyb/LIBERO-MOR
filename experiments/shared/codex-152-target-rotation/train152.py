"""A single stage-specific holdout. No validation arrays, policy selection or restart."""
from __future__ import annotations

import argparse
from hashlib import sha256
from pathlib import Path
import sys
from time import monotonic
from unittest.mock import patch

import numpy as np

import protocol152 as p
from protocol152 import ACCUM, ARM_PINS, CAMERAS, CHUNK, DEV, MICRO, SEED, STEPS, corpus, digest, net, require, write
from factor_data import Dataset, digest_file, tensor_id
from factor_train import checkpoint


class Selected(Dataset):
    def __init__(self,root,held):
        self.keys = p.pool.selected(held)
        self.samples = []
        for key,row in zip(self.keys,p.spec(held)['samples'],strict=True):
            path = root/corpus.directory(key)
            require(path.resolve(strict=True)==path and corpus.target_id(key)!=held,'wrong training key')
            arrays = []
            for field,shape,dtype in [('images',(2,3,256,256),np.uint8),('state',(8,),np.float32),
                                       ('action',(7,),np.float64)]:
                f = path/(field+'.npy')
                require(digest_file(f)==row['files'][field],'unknown demonstration')
                x = np.load(f,allow_pickle=False,mmap_mode='r')
                require(x.shape==(235,*shape) and x.dtype==dtype,'wrong tensor')
                arrays.append(x)
            self.samples.append((*arrays,row['instruction']))


def checked_loss(policy,ds,indices,pre,noise,times,offset,token_pins):
    """Observe the two active cameras on the actual loss path, before internal resizing."""
    import torch
    from lerobot.policies.smolvla import modeling_smolvla as sm
    batch = ds.batch(indices,pre)
    tokens = batch[sm.OBS_LANGUAGE_TOKENS]
    require(tokens.shape==(MICRO,48) and bool(batch[sm.OBS_LANGUAGE_ATTENTION_MASK][:,0].all()),'language')
    token_rows = tokens.detach().cpu().numpy()
    for j,(index,_) in enumerate(indices):
        name = DEV[corpus.target_id(ds.keys[index])]
        pin = sha256(token_rows[j].tobytes()).hexdigest()
        require(token_pins.setdefault(name,pin)==pin,'tokenizer drift')
    require(len(token_pins)==len(set(token_pins.values()))==2,'language collision')
    first = [j for j,(_,t) in enumerate(indices) if t==0]
    observed = []
    prepare = policy.prepare_images
    def monitor(value):
        require(value is batch and list(policy.config.image_features)==list(CAMERAS),'wrong public view order')
        images,masks = prepare(value)
        require(len(images)==len(masks)==2 and all(x.shape==(MICRO,3,512,512) for x in images)
                and all(y.shape==(MICRO,) and bool(y.all()) for y in masks),'inactive camera')
        if first:
            views = []
            for camera in CAMERAS:
                data = value[camera]
                require(data.shape==(MICRO,3,256,256) and data.dtype==torch.float32,'unexpected tensor profile')
                raw = data[first].detach().cpu()
                rgb = (255*raw).round().to(torch.uint8)
                require(torch.equal(rgb.float().div_(255.),raw),'transformed sensor input')
                views.append([tensor_id(frame) for frame in rgb])
            observed.extend([offset+j,a,b] for j,a,b in zip(first,*views,strict=True))
        return images,masks
    with patch.object(policy,'prepare_images',monitor),torch.amp.autocast('cuda',dtype=torch.bfloat16):
        loss,_ = policy.forward(batch,noise=noise,time=times)
    require(len(observed)==len(first) and bool(torch.isfinite(loss)),'missing observation or nonfinite loss')
    return loss,observed


def fit(policy,ds,held,pre):
    import torch
    policy.eval()
    values = []
    ids = p.controls(held)
    with torch.no_grad(),torch.random.fork_rng(devices=[0]):
        torch.manual_seed(p.FIT_SEED)
        for j in (0,4):
            batch = ds.batch(ids[j:j+4],pre)
            fixed = policy.model.sample_noise((4,CHUNK,32),'cuda')
            with torch.amp.autocast('cuda',dtype=torch.bfloat16):
                losses,_ = policy.forward(batch,noise=fixed,time=torch.full((4,),.5,device='cuda'),reduction='none')
            values.extend(losses.detach().float().cpu().tolist())
    policy.train()
    require(p.numbers(values,8),'fit loss')
    return values


def gate(policy,ds,held,pre):
    import torch
    batch = p.gate_batch(held)
    tokens = {}
    net.seed_all(SEED)
    noise = policy.model.sample_noise((MICRO,CHUNK,32),'cuda')
    times = policy.model.sample_time(MICRO,'cuda')
    loss,views = checked_loss(policy,ds,batch,pre,noise,times,0,tokens)
    loss.backward()
    norm = torch.nn.utils.clip_grad_norm_(policy.parameters(),10.,error_if_nonfinite=True)
    result = dict(identity=p.identity(held),inputs=ARM_PINS[held],checks=batch,views=views,updates=0,
                  loss=float(loss.detach()),norm=float(norm),token_pins=tokens)
    print('gate',held,p.verify_gate(result,held),flush=True)
    return result


def train(policy,ds,held,pre,gate_receipt,out):
    import torch
    gate_pin = p.verify_gate(gate_receipt,held)
    params = [x for x in policy.parameters() if x.requires_grad]
    require(all(x.dtype==torch.float32 for x in params),'unexpected optimizer precision')
    opt = torch.optim.AdamW(params,lr=p.rate(1),betas=(.9,.95),eps=1e-8,weight_decay=1e-10)
    initial = fit(policy,ds,held,pre)
    net.seed_all(SEED)
    used,views,history = [],[],[]
    tokens = {}
    positions = p.positions(held)
    expected = dict((k,[a,b]) for k,a,b in p.expected_views(held,positions))
    rng = sha256()
    begin = monotonic()
    for step in range(1,STEPS+1):
        rate = p.rate(step)
        opt.param_groups[0]['lr'] = rate
        opt.zero_grad(set_to_none=True)
        mean = 0.
        pending,visible = [],[]
        for _ in range(ACCUM):
            i = len(used)+len(pending)
            batch = positions[i:i+MICRO]
            noise = policy.model.sample_noise((MICRO,CHUNK,32),'cuda')
            times = policy.model.sample_time(MICRO,'cuda')
            rng.update(noise.cpu().numpy().tobytes())
            rng.update(times.cpu().numpy().tobytes())
            loss,seen = checked_loss(policy,ds,batch,pre,noise,times,i,tokens)
            require(tokens==gate_receipt['token_pins'] and all(expected[j]==[a,b] for j,a,b in seen),
                    'unknown language or camera mismatch before update')
            (loss/ACCUM).backward()
            mean += float(loss.detach())/ACCUM
            pending.extend(batch)
            visible.extend(seen)
        norm = float(torch.nn.utils.clip_grad_norm_(params,10.,error_if_nonfinite=True))
        require(p.numbers([mean,norm],2) and norm>0,'no valid optimizer step')
        opt.step()
        used.extend(pending)
        views.extend(visible)
        history.append([step,mean,norm,rate])
        if step==1 or not step%25:
            print('step',step,'seconds',round(monotonic()-begin,2),'witnesses',len(views),flush=True)
    require(used==positions,'position drift')
    result = dict(identity=p.identity(held),inputs=ARM_PINS[held],gate=gate_pin,schedule=digest(used),
                  updates=step,noise=rng.hexdigest(),snapshot=checkpoint(policy,out,step),initial_fit=initial,
                  final_fit=fit(policy,ds,held,pre),views=views,token_pins=tokens,history_digest=digest(history))
    print('trained',held,p.verify_training(result,held,gate_receipt),flush=True)
    write(out/'history.json',history)
    return result


def execute(a):
    require(__debug__ and (a.gate is None)==(a.pin is None),'missing gate pin')
    held = a.held
    if a.gate is not None:
        record = p.read(a.gate)
        require(p.verify_gate(record,held)==a.pin,'unverified zero-step check')
    a.out.mkdir()
    write(a.out/'attempt.json',dict(identity=p.identity(held),gate=a.pin))
    net.seed_all(SEED)
    ds = Selected(a.root.resolve(strict=True),held)
    policy,pre,_ = net.load(a.base.resolve(strict=True))
    policy.float()
    net.sdpa(policy)
    net.install(policy,'A0')
    policy.train()
    require(not {'mujoco','oracle','audit'}.intersection(sys.modules),'simulation in training process')
    if a.gate is None:
        result = gate(policy,ds,held,pre)
    else:
        result = train(policy,ds,held,pre,record,a.out)
    write(a.out/'complete.json',result)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('root','base','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--held',type=int,choices=range(3),required=True)
    ap.add_argument('--gate',type=Path)
    ap.add_argument('--pin')
    execute(ap.parse_args())
