"""One-shot stage-target rotation. Only 030 development pairs and eight fit controls per arm."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import sys

import exposure152 as x
from exposure152 import p,require,digest,LAYOUTS
import factor_eval as ev
import factor_rollout_audit as audit
from smolvla_external import INTERFACE

ELIGIBILITY = '8ad2b5e15068b337dc03d5f3a59ba9aa03db7fbd210b16608746ccdd4a628aac'
ADAPTER = ev.HERE/'factor_policy.py'
LANES = (-1,0,1)


@lru_cache(maxsize=1)
def proof():
    doc,_ = x.check()
    require(digest(doc)==ELIGIBILITY and x.RESET_SEED==60500,'unsigned input commitments')
    return doc


def fit(h):
    keys = p.pool.selected(h)
    return [keys[i] for i,t in p.controls(h)]


def roster(h,lane):
    require(type(h) is int and h in range(3) and type(lane) is int and lane in LANES,'scope')
    pilot = [(h,40,'original',letter) for letter in 'AB']
    if lane==-1:
        return pilot
    heldback = [k for k in x.val_keys() if k[1]%2==lane and k not in pilot]
    return sorted(heldback+fit(h)[4*lane:4*lane+4])


def plan(h,lane):
    keys = roster(h,lane)
    weights = proof()['arms'][h]['snapshot']
    iface = dict(INTERFACE,name='SmolVLA-dev-A0',revision=weights)
    source = sha256(ADAPTER.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    require(all(ev.instruction(k) for k in keys) and iface['horizon']==10,'invalid command or horizon')
    return dict(schema='smol-target-rotation-rollout-v1',eligibility=ELIGIBILITY,held=h,lane=lane,
                adapter=dict(interface=iface,file_sha256=source),reset=x.RESET_SEED,steps=235,hz=20,
                keys=[list(k) for k in keys])


def ledger(rows):
    return b''.join(p.encode(r)+b'\n' for r in rows)


def verify(doc,h,lane,state_ids=None):
    require(set(doc)=={'plan','rows','ledger'} and doc['plan']==plan(h,lane),'unbound policy or roster')
    rows = doc['rows']
    require(type(rows) is list and sha256(ledger(rows)).hexdigest()==doc['ledger'],'changed evidence')
    if state_ids is None:
        state_ids = {}
    refs = ev.baseline()
    for key,row in zip(roster(h,lane),rows,strict=True):
        require(set(row)==set('key first first_t score partner_terminal partner_clear motion handover terminal '
                              'physics actions horizon state8 cpu'.split()),'unexpected fields')
        if key[1]<40:
            require(row['state8']==p.evidence()[key][0]['state8'],'fit input mismatch')
        audit.metrics(row,key,refs,state_ids)
    return digest(doc)


def pilots(docs):
    require(type(docs) is list and len(docs)==3,'all pilots required')
    for i,doc in enumerate(docs):
        verify(doc,i,-1)
    return digest(docs)


def evaluate(out,h,lane,policy,egl):
    refs = ev.baseline()
    keys = roster(h,lane)
    for task in sorted(set(k[0] for k in keys)):
        env,states = ev.open_scene(task,resolved_egl=egl)
        try:
            with ProcessPoolExecutor(max_workers=1,mp_context=multiprocessing.get_context('spawn')) as pool:
                pending = None
                for key in keys:
                    t,i,layout,letter = key
                    if t!=task:
                        continue
                    ref = refs[t,i][LAYOUTS.index(layout)]['AB'.index(letter)][:4]
                    if i>=40:
                        require(ref==x.packets()[key],'changed evaluation input')
                    print('start',*key,flush=True)
                    live,actions,initial = ev.rollout(env,states,key,ref,policy=policy)
                    if pending is not None:
                        ev.save_result(out,pending)
                    pending = live,initial,pool.submit(ev.replay,key,ref,actions)
                ev.save_result(out,pending)
        finally:
            env.close()


def run(a):
    h,lane = a.held,a.lane
    require(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'DIAG_SNAPSHOT' not in os.environ
            and not {'mujoco','libero','torch'}.intersection(sys.modules),'invalid initialization')
    binding = plan(h,lane)
    if lane==-1:
        require(a.pin is None,'pilot must be first')
    else:
        completed = [p.read(a.out/f'{i}--1'/'complete.json') for i in range(3)]
        require(a.pin==pilots(completed),'missing signed pilot')
    folder = a.out/f'{h}-{lane}'
    folder.mkdir(exist_ok=False)
    p.write(folder/'requested.json',binding)
    model = a.training/f'train{h}'
    receipt = p.read(model/'complete.json')
    weights = model/f'weights-{p.STEPS}.safetensors'
    require(model.resolve(strict=True)==model and digest(receipt)==proof()['arms'][h]['receipt']
            and ev.digest_file(weights)==receipt['snapshot'],'wrong training or weights')
    a.adapter = ADAPTER
    os.environ.update(SMOLVLA_LIBERO=str(a.base.resolve(strict=True)),DIAG_ROUTE='A0',DIAG_SHA256=receipt['snapshot'],
                      DIAG_SNAPSHOT=str(weights),MUJOCO_GL='egl',PYOPENGL_PLATFORM='egl',__GL_THREADED_OPTIMIZATIONS='0')
    path = folder/'dev.jsonl'
    with ev.v.device(a.gpu):
        egl = ev.v.resolve_egl_device(a.gpu)
        os.environ.update(MUJOCO_EGL_DEVICE_ID=str(egl),CUDA_VISIBLE_DEVICES='')
        with ev.v.worker(a) as policy:
            require(binding['adapter']==policy.info,'unexpected adapter or checkpoint')
            policy.smoke_check()
            evaluate(path,h,lane,policy,egl)
    rows = [json.loads(r) for r in path.read_bytes().splitlines()]
    doc = dict(plan=binding,rows=rows,ledger=ev.digest_file(path))
    print('verified ledger',verify(doc,h,lane),flush=True)
    p.write(folder/'complete.json',doc)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ('base','training','out'):
        ap.add_argument('--'+name,type=Path,required=True)
    ap.add_argument('--held',type=int,choices=range(3),required=True)
    ap.add_argument('--lane',type=int,choices=LANES,required=True)
    ap.add_argument('--gpu',type=int,required=True)
    ap.add_argument('--worker-python',required=True)
    ap.add_argument('--pin')
    run(ap.parse_args())
