"""Private, no learned forward: exercise actual batched and single-frame codecs."""
import argparse
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import numpy as np

import contract161 as c
from contract161 import N, W, K, p, require
from factor_data import Dataset, digest_file, tensor_id, write
from rebuild151 import files
from vla_diag_chunk_contract import check_chunk, normalization_error


def sample(root, i):
    src = c.inputs()[i]['sample']
    key = tuple(src['key'])
    path = root / p.corpus.directory(key)
    require(path.resolve(strict=True) == path, 'unexpected demo location')
    files(path,key)
    arrays = []
    for field, shape, dtype in [('images',(N,2,3,256,256),np.uint8), ('state',(N,8),np.float32),
                                ('action',(N,7),np.float64)]:
        x = np.load(path / (field+'.npy'), allow_pickle=False, mmap_mode='r')
        require(x.shape == shape and x.dtype == dtype, 'tensor profile')
        arrays.append(x)
    sign = [1. if 65 <= t < 187 else -1. for t in range(N)]
    require(np.array_equal(arrays[-1][:,6],sign), 'teacher gripper phase mismatch')
    return (*arrays, src['instruction'])


def single(data, t):
    import torch
    rgb, state, _, text = data
    return {'observation.images.image':torch.from_numpy(rgb[t,0].copy()).float().div_(255),
            'observation.images.image2':torch.from_numpy(rgb[t,1].copy()).float().div_(255),
            'observation.state':torch.from_numpy(state[t].copy()), 'task':text}


def no_target(query):
    # transition_to_batch always emits a canonical ACTION key (None without supervision).
    require('action' in query and query['action'] is None and 'actions_id_pad' not in query,
            'unexpected label or query schema')


def check_loss(policy, batch):
    """Real outer loss wrapper, synthetic constant inner losses; no predictions."""
    import torch
    b = len(batch['action'])
    counts = (~batch['actions_id_pad']).sum(1)
    def sentinel(images, masks, tokens, language_mask, state, labels, noise, time):
        require(labels.shape == (b,W,32) and torch.equal(labels[:,:,:7],batch['action']) and
                not bool(labels[:,:,7:].any()), 'padded action shape')
        require(state.shape == (b,32) and torch.equal(state[:,:8],batch['observation.state']) and
                not bool(state[:,8:].any()), 'padded state shape')
        losses = torch.ones_like(labels)
        losses[:,:,7:] = 2.
        return losses
    with patch.object(policy.model, 'forward', sentinel):
        each, _ = policy.forward(batch,reduction='none')
        mean, _ = policy.forward(batch)
    expect = counts * (7+2*25) / (W*32)
    require(torch.allclose(each,expect,rtol=0,atol=1e-6) and
            torch.allclose(mean,expect.mean(),rtol=0,atol=1e-6), 'changed masked reduction')


class Control(Dataset):
    def __init__(self, data):
        self.samples = [data]


def audit(root, i, policy, pre, post, stats):
    import torch
    from lerobot.policies.smolvla import modeling_smolvla as sm
    data = sample(root,i)
    ds = Control(data)
    rgb, state, act, _ = data
    token = c.inputs()[i]['token']
    row = dict(index=i, token=token, inputs_equal=0, reduction_checks=0, state_error=0.)
    trace = sha256()
    for begin in range(0,N,p.MICRO):
        times = list(range(begin,min(N,begin+p.MICRO)))
        batch = ds.batch([(0,t) for t in times],pre)
        for j,t in enumerate(times):
            query = pre(single(data,t))
            fields = (*p.CAMERAS,'observation.state',sm.OBS_LANGUAGE_TOKENS,sm.OBS_LANGUAGE_ATTENTION_MASK)
            no_target(query)
            for name in fields:
                src, other = batch[name][j:j+1], query[name]
                require(src.dtype == other.dtype and torch.equal(src,other), 'train/query difference: '+name)
                trace.update(bytes.fromhex(tensor_id(src)))
            require(tensor_id(query[sm.OBS_LANGUAGE_TOKENS]) == token, 'unexpected language')
            for cam, name in enumerate(p.CAMERAS):
                require(torch.equal(batch[name][j].cpu(),torch.from_numpy(rgb[t,cam].copy()).float()/255.),
                        'view changed')
            row['inputs_equal'] += 1
        state_err = normalization_error(state[times],batch['observation.state'].cpu().numpy(),
                                        stats['observation.state.mean'],stats['observation.state.std'])
        row['state_error'] = max(row['state_error'],state_err)
        check_loss(policy,batch)
        row['reduction_checks'] += len(times)
        decoded = []
        for j in range(K):
            step = post(batch['action'][:,j,:].clone())
            if isinstance(step,dict):
                step = step['action']
            decoded.append(step.float().cpu().numpy())
        raw = np.stack(decoded,axis=1)
        result = check_chunk(act,times,labels=batch['action'].cpu().numpy(),
                             is_pad=batch['actions_id_pad'].cpu().numpy(),decoded=raw,
                             mean=stats['action.mean'],std=stats['action.std'],gripper=6)
        for key, val in result.items():
            row[key] = max(row.get(key,0.),val) if key.endswith('_error') else row.get(key,0)+val
        trace.update(bytes.fromhex(tensor_id(batch['action'])))
        trace.update(raw.tobytes())
    return dict(row,trace=trace.hexdigest())


def run(a):
    import torch
    from safetensors.torch import load_file
    from lerobot.processor import converters, normalize_processor as norm
    require(digest_file(Path(converters.__file__)) == c.CONVERTER, 'converter drift')
    require(__debug__ and digest_file(Path(norm.__file__)) == c.NORM,'changed normalization')
    lane = int(a.pin is not None)
    if lane:
        require(c.verify(p.read(a.out.parent/'pilot'/'complete.json'),0) == a.pin,'pilot changed')
    plan = c.plan(lane)
    a.out.mkdir()
    write(a.out/'attempt.json',plan)
    p.net.seed_all(p.SEED)
    policy, pre, post = p.net.load(a.base)
    policy.float().eval()
    cfg = policy.config
    require((cfg.max_action_dim,cfg.max_state_dim,cfg.n_action_steps) == (32,32,K) and
            list(cfg.image_features) == list(p.CAMERAS) and not cfg.adapt_to_pi_aloha,'wrong config')
    stats = {k:v.numpy() for k,v in load_file(str(a.base/'policy_preprocessor_step_5_normalizer_processor.safetensors')).items()}
    rows = []
    with torch.no_grad():
        for i in plan['ids']:
            print('start',i,flush=True)
            row = audit(a.root.resolve(strict=True),i,policy,pre,post,stats)
            write(a.out/f'{i}.json',row)
            rows.append(row)
    doc = dict(plan=plan,pilot=a.pin,rows=rows)
    print('contract', c.verify(doc,lane,a.pin),flush=True)
    write(a.out/'complete.json',doc)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('root','base','out'):
        ap.add_argument('--'+name, required=True,type=Path)
    ap.add_argument('--pin')
    run(ap.parse_args())
