"""Trusted development probe. Never pass teacher actions to the network."""
import argparse
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

import design162 as d
from design162 import c, p, require, digest, score
from factor_data import write, tensor_id, digest_file
from probe161 import no_target, sample, single


def load(base, training, h):
    from safetensors.torch import load_model
    from lerobot.processor import converters, normalize_processor as norm
    require(digest_file(Path(norm.__file__))==c.NORM and digest_file(Path(converters.__file__))==c.CONVERTER,
            'unexpected processors')
    p.net.seed_all(d.SEED)
    model, pre, post = p.net.load(base)
    model.float()
    if h >= 0:
        folder = training/f'train{h}'
        ckpt = folder/'weights-300.safetensors'
        require(folder.resolve(strict=True)==folder and p.read(folder/'complete.json')==p.read(p.HERE/'training.json')[h]
                and digest_file(ckpt)==d.weights()[h], 'unexpected weights')
        missing, extra = load_model(model,str(ckpt),strict=True,device='cpu')
        require(not missing and not extra,'incomplete snapshot')
    p.net.sdpa(model)
    p.net.install(model,'A0')
    model.eval()
    require(not {'mujoco','audit','oracle','factor_eval'}.intersection(sys.modules),'simulator import')
    return model,pre,post


def predict(model, pre, post, raw, t, language, observed, noises):
    import torch
    from lerobot.policies.smolvla import modeling_smolvla as sm
    require(set(raw)=={'observation.state','observation.images.image','observation.images.image2','task'}, 'input fields')
    model.reset()
    batch = pre(raw)
    no_target(batch)
    require(tensor_id(batch[sm.OBS_LANGUAGE_TOKENS])==language,'changed prompt')
    for field in (*p.CAMERAS,'observation.state',sm.OBS_LANGUAGE_TOKENS,sm.OBS_LANGUAGE_ATTENTION_MASK):
        observed.update(bytes.fromhex(tensor_id(batch[field])))
    p.net.seed_all(d.SEED+t)
    noise = model.model.sample_noise((1,50,32),'cuda')
    noises.update(bytes.fromhex(tensor_id(noise)))
    # The same batch-one adapter as A0, with explicit shared noise and logging before clip.
    with torch.inference_mode():
        chunk = model.predict_action_chunk(batch,noise=noise)
        require(chunk.shape==(1,50,7) and bool(torch.isfinite(chunk).all()),'invalid prediction')
        prefix = []
        for j in range(c.K):
            y = post(chunk[:,j,:])
            if isinstance(y,dict):
                y = y['action']
            prefix.append(y.detach().float().cpu().numpy().reshape(7))
        out = np.stack(prefix)
        require(np.isfinite(out).all(),'nonfinite prediction')
        return out[:min(c.K,c.N-t)]


def score_file(path, teacher):
    require(path.is_file() and not path.is_symlink(),'missing private output')
    raw = np.load(path,allow_pickle=False)
    require(raw.dtype == np.float32 and raw.shape == (234,7),'prediction format')
    result = score.measure(teacher[1:],raw,d.PHASES)
    d.check_result(result)
    return dict(proposed=digest_file(path),valid=len(raw),score=result)


def run(a):
    require(__debug__, 'optimized Python')
    plan = d.plan(a.arm,a.pin is None)
    if a.pin is not None:
        pilots = [p.read(a.out.parent/('pilot'+str(h))/'complete.json') for h in d.MODELS]
        d.join(pilots)
        require(digest(pilots)==a.pin,'unverified pilot')
    a.out.mkdir()
    write(a.out/'attempt.json',dict(plan=plan,pilot=a.pin))
    policy = load(a.base,a.training,a.arm)
    rows = []
    for i in plan['ids']:
        data = sample(a.root.resolve(strict=True),i)
        language = c.inputs()[i]['token']
        observed, noises = sha256(),sha256()
        parts = []
        for t in d.STARTS:
            write(a.out/f'claim-{i}-{t}.json',[d.VERSION,plan['weights'],i,t,d.SEED+t])
            parts.append(predict(*policy,single(data,t),t,language,observed,noises))
        path = a.out/f'predicted-{i}.npy'
        with path.open('xb') as f:
            np.save(f,np.concatenate(parts),allow_pickle=False)
        row = dict(index=i,observed=observed.hexdigest(),noise=noises.hexdigest(),calls=len(parts),
                   **score_file(path,data[2]))
        write(a.out/f'{i}.json',row)
        rows.append(row)
        print('complete',i,len(parts),flush=True)
    doc = dict(plan=plan,pilot=a.pin,rows=rows)
    print('actions',d.verify(doc,a.arm,a.pin),flush=True)
    write(a.out/'complete.json',doc)


def verify_files(a):
    """CPU-only: recompute each summary from private outputs and original targets."""
    import os
    require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules,'CPU recount only')
    doc = p.read(a.out/'complete.json')
    pin = d.verify(doc,a.arm,a.pin)
    for row in doc['rows']:
        i = row['index']
        data = sample(a.root.resolve(strict=True),i)
        expected = score_file(a.out/f'predicted-{i}.npy',data[2])
        require(all(row[k]==v for k,v in expected.items()),'private recount mismatch')
        for t in d.STARTS:
            require(p.read(a.out/f'claim-{i}-{t}.json')==[d.VERSION,d.weights()[a.arm],i,t,d.SEED+t], 'dispatch drift')
    print('recount',pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('base','training','root','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--arm',type=int,choices=d.MODELS,required=True)
    ap.add_argument('--pin')
    ap.add_argument('--recount',action='store_true')
    a = ap.parse_args()
    (verify_files if a.recount else run)(a)
