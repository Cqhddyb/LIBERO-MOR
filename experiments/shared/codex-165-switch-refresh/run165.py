"""Trusted development runner. Never reissue a previous 162 model request."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import sys

import numpy as np

import design165 as x
from design165 import c, d, p, score, digest, require
import run162 as prior
from factor_data import write, tensor_id, digest_file
from probe161 import sample, single


def camera_state(data,q,s):
    rgb,state,_,text=data
    earlier=state[s].copy()
    later=state[s+1].copy()
    stale=later.copy()
    stale[6:8]=earlier[6:8]
    require(not np.array_equal(stale,later),'no measurable finger change')
    def key(t,v):
        return digest([text,sha256(rgb[t].tobytes()).hexdigest(),sha256(v.tobytes()).hexdigest()])
    labels=[key(s,earlier),key(s+1,later),key(s+1,stale)]
    require(len(set(labels+[key(q,state[q])]))==4,'unchanged packet')
    return [(s,earlier),(s+1,later),(s+1,stale)],labels


def previous(root,h,i,data):
    sub='pilot' if i==d.ids(h)[0] else 'rest'
    path=root/(sub+str(h))/f'predicted-{i}.npy'
    doc=x.original()[h,i]
    require(path.resolve(strict=True)==path and digest_file(path)==doc['proposed'],'source changed')
    results=prior.score_file(path,data[2])
    require(all(doc[k]==v for k,v in results.items()),'unmatched old predictions')
    return np.load(path,allow_pickle=False)


def inputs(data):
    rows,labels=[],[]
    for q,s in x.EDGES.values():
        changes,sources=camera_state(data,q,s)
        rows.extend((q,t,state) for t,state in changes)
        labels.extend(sources)
    return rows,labels


def analyze(old,path):
    fresh=np.load(path,allow_pickle=False)
    require(fresh.shape==(6,10,7) and fresh.dtype==np.float32 and np.isfinite(fresh).all(),'output drift')
    results={}
    for j,(k,(_,s)) in enumerate(x.EDGES.items()):
        # The earlier array starts at controller index 1; new blocks at s and s+1.
        switch,updated,stale=fresh[3*j:3*j+3]
        results[k]=score.measure(k=='close',old[s-1:s+3],switch[:4],updated[:3],stale[:3])
    return dict(raw=digest_file(path),scores=results)


def stream_pins(tensors):
    # 162 logs a hash of the concatenated per-tensor digests, not concatenated tensor bytes.
    records={t:bytes.fromhex(pin) for t,pin in tensors.items()}
    return sha256(b''.join(records.values())).hexdigest(),{t:sha256(v).hexdigest() for t,v in records.items()}


def noise(model):
    tensors={}
    for t in d.STARTS:
        p.net.seed_all(d.SEED+t)
        tensors[t]=tensor_id(model.model.sample_noise((1,50,32),'cuda'))
    return stream_pins(tensors)


def execute(a):
    require(__debug__,'optimized Python')
    plan=x.plan(a.arm,a.pin is None)
    if a.pin is not None:
        pilots=[p.read(a.out.parent/('pilot'+str(h))/'complete.json') for h in d.MODELS]
        x.join(pilots)
        require(digest(pilots)==a.pin,'pilot missing')
    a.out.mkdir()
    write(a.out/'attempt.json',dict(plan=plan,pilot=a.pin))
    policy=prior.load(a.base,a.training,a.arm)
    stream,by_time=noise(policy[0])
    rows=[]
    for i in plan['ids']:
        data=sample(a.root.resolve(strict=True),i)
        old=previous(a.previous,a.arm,i,data)
        require(x.original()[a.arm,i]['noise']==stream,'old noise mismatch')
        batch,sources=inputs(data)
        seen=[]
        blocks=[]
        for (q,t,state),source in zip(batch,sources,strict=True):
            raw=single(data,t)
            raw['observation.state'].copy_(raw['observation.state'].new_tensor(state))
            require(np.array_equal(raw['observation.state'].numpy(),state),'wrong supplied state')
            identity=[x.VERSION,plan['weights'],source,by_time[q]]
            write(a.out.parent/('lock-'+digest(identity)+'.json'),identity)
            observed,noises=sha256(),sha256()
            # q selects the old seed, not the source frame! Both q are far from the tail.
            v=prior.predict(*policy,raw,q,c.inputs()[i]['token'],observed,noises)
            require(noises.hexdigest()==by_time[q],'unmatched flow noise')
            seen.append(observed.hexdigest())
            blocks.append(v)
        path=a.out/f'{i}.npy'
        with path.open('xb') as f:
            np.save(f,np.stack(blocks),allow_pickle=False)
        row=dict(index=i,calls=len(blocks),noise=stream,observed=seen,sources=sources,**analyze(old,path))
        write(a.out/f'{i}.json',row)
        rows.append(row)
        print('verified',i,flush=True)
    doc=dict(plan=plan,pilot=a.pin,rows=rows)
    print('refresh',x.verify(doc,a.arm,a.pin),flush=True)
    write(a.out/'complete.json',doc)


def cpu(a):
    require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules,'CPU only')
    doc=p.read(a.out/'complete.json')
    pin=x.verify(doc,a.arm,a.pin)
    for row in doc['rows']:
        i=row['index']
        data=sample(a.root.resolve(strict=True),i)
        old=previous(a.previous,a.arm,i,data)
        result=analyze(old,a.out/f'{i}.npy')
        require(row['sources']==inputs(data)[1] and all(row[k]==v for k,v in result.items()),'invalid saved scores')
    print('recount',pin,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('base','training','root','out','previous'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--arm',type=int,choices=d.MODELS,required=True)
    ap.add_argument('--pin')
    ap.add_argument('--recount',action='store_true')
    a=ap.parse_args()
    (cpu if a.recount else execute)(a)
