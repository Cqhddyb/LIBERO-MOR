"""Only eight fixed training controls per adaptation. No validation or automatic retries."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import contract255 as c
from contract255 import HERE, p, read, encode, digest, require
import factor_eval as ev
import factor_rollout_audit as audit
from smolvla_external import INTERFACE

TRAINING = 'e72a06310135301f2805a558c463195c39a1ebc51ece8c075f003178419308a8'
ADAPTER = ev.HERE/'factor_policy.py'
INPUTS = HERE/'fit-inputs.json'


@lru_cache(None)
def training():
    docs = read(HERE/'training.json')
    require(c.verify_all(docs, read(HERE/'gates.json')) == TRAINING, 'wrong adaptations')
    return docs


def selected(h):
    require(type(h) is int and h in range(3), 'arm')
    samples = p.spec(h)['samples']
    rows = [samples[i] for i,t in p.controls(h) if t == 0]
    require(len(rows) == len({tuple(x['key']) for x in rows}) == 8, 'missing or repeated controls')
    for x in rows:
        k = tuple(x['key'])
        require(k[0] in range(3) and k[1] in range(20,40) and p.corpus.target_id(k) != h
                and x['instruction'] == ev.instruction(k), 'out-of-scope input')
    return rows


def project():
    # Select only the six registered training (task,init) groups from the public hash inventory.
    # No validation row is decoded. The execution archive only needs the resulting projection.
    from dev_home import pinned
    from dev_visibility import INPUT
    table = pinned(ev.HERE/'dev_views.json',INPUT)
    corpus = json.loads(pinned(ev.HERE/'dev_corpus.json',audit.CORPUS))
    demos = {tuple(d['key']):d for d in corpus['rows']}
    require(len(demos)==180 and all(20 <= k[1] < 40 for k in demos), 'not the training corpus')
    result = []
    for h in range(3):
        arm = []
        for sample in selected(h):
            key = tuple(sample['key'])
            task,i,layout,letter = key
            match, = re.findall((r'\{[^{}]*?"init":%d,[^{}]*?"task":%d\}' % (i,task)).encode(),table)
            ref = json.loads(match)['records'][ev.LAYOUTS.index(layout)]['AB'.index(letter)][:4]
            d = demos[key]
            require(d['cpu'] is True and d['files'] == sample['files'] and ref[0] == d['handover']
                    and ref[1:3] == sample['first'] and (ref[3] == d['state8']) == d['raw_agrees'], 'training projection')
            arm.append(dict(key=list(key),ref=ref,state8=d['state8']))
        result.append(arm)
    return result


def plan(h):
    expected = selected(h)
    projection = read(INPUTS)
    require(digest(projection) == INPUT_PIN, 'unregistered inputs')
    rows = projection[h]
    for sample,row in zip(expected,rows,strict=True):
        require(sample['key'] == row['key'] and sample['first'] == row['ref'][1:3], 'input changed')
    trained = training()[h]
    adapter = dict(interface=dict(INTERFACE,name='SmolVLA-dev-A0',revision=trained['snapshot']),
                   file_sha256=sha256(ADAPTER.read_bytes().replace(b'\r\n',b'\n')).hexdigest())
    return dict(kind='execution-aligned-fit-v1', held=h, training=TRAINING, receipt=digest(trained),
                adapter=adapter, reset=60500, ticks=235, hz=20, inputs=rows)


def validate(doc, h):
    expected = plan(h)
    require(set(doc) == {'plan','rows','ledger'} and digest(doc['plan']) == digest(expected), 'wrong fit plan')
    rows = doc['rows']
    require(type(rows) is list and len(rows) == 8 and doc['ledger'] == sha256(b''.join(encode(r)+b'\n' for r in rows)).hexdigest(),
            'incomplete evaluation')
    states = {}
    for row,case in zip(rows,expected['inputs'],strict=True):
        k = tuple(case['key'])
        require(set(row) == set('key first first_t score partner_terminal partner_clear motion handover terminal '
                                'physics actions horizon state8 cpu'.split()) and row['state8'] == case['state8'], 'fit evidence')
        refs = {k[:2]:{ev.LAYOUTS.index(k[2]):{'AB'.index(k[3]):case['ref']}}}
        audit.metrics(row,k,refs,states)
    return digest(doc)


def summary(docs):
    require(type(docs) is list and len(docs)==3, 'all arms required')
    result = []
    for h,doc in enumerate(docs):
        pin = validate(doc,h)
        rows = doc['rows']
        correct = [r['first']==r['key'][-1] for r in rows]
        fit = training()[h]
        result.append(dict(arm=h,ledger=pin,trials=8,first_correct=sum(correct),
                           no_first=sum(r['first']=='none' for r in rows),
                           strict=sum(r['score']['strict'] for r in rows),
                           other_run3=sum(r['score']['other_run3'] for r in rows),
                           passes=c.fit_gate(fit['initial_fit'],fit['final_fit'],correct)))
    return dict(arms=result,eligible=all(r['passes'] for r in result),held_out_score=None,can_issue=False)


def exclusive(gpu,worker):
    reply = subprocess.check_output(['nvidia-smi','-i',str(gpu),'--query-compute-apps=pid',
                                     '--format=csv,noheader,nounits'],timeout=15)
    seen = {int(x) for x in reply.split()}
    require(worker.proc.pid in seen and seen <= {worker.proc.pid,os.getpid()}, 'GPU contention')


def run(args):
    h = args.held
    binding = plan(h)
    require(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == '' and 'DIAG_SNAPSHOT' not in os.environ
            and not {'mujoco','libero','torch'}.intersection(sys.modules), 'initialization')
    grant = HERE/f'fit-{h}.grant'
    require(args.release == digest(binding) and grant.is_file() and not grant.is_symlink()
            and grant.read_bytes()==encode(binding)+b'\n', 'no matching release')
    out = HERE/f'fit-{h}'
    out.mkdir(mode=0o700)
    p.write(out/'requested.json',binding)
    model = args.training/f'train{h}'
    weights = model/'weights-300.safetensors'
    receipt = read(model/'complete.json')
    require(model.resolve(strict=True)==model and not weights.is_symlink() and digest(receipt)==binding['receipt']
            and ev.digest_file(weights)==receipt['snapshot'], 'different training')
    args.adapter = ADAPTER
    os.environ.update(SMOLVLA_LIBERO=str(args.base.resolve(strict=True)),DIAG_ROUTE='A0',DIAG_SHA256=receipt['snapshot'],
                      DIAG_SNAPSHOT=str(weights),MUJOCO_GL='egl',PYOPENGL_PLATFORM='egl',__GL_THREADED_OPTIMIZATIONS='0')
    path = out/'dev.jsonl'
    with ev.v.device(args.gpu):
        egl = ev.v.resolve_egl_device(args.gpu)
        os.environ.update(MUJOCO_EGL_DEVICE_ID=str(egl),CUDA_VISIBLE_DEVICES='')
        with ev.v.worker(args) as policy:
            require(binding['adapter']==policy.info,'unexpected adapter or checkpoint')
            policy.smoke_check()
            exclusive(args.gpu,policy)
            for task in range(3):
                env,states = ev.open_scene(task,resolved_egl=egl)
                try:
                    with ProcessPoolExecutor(max_workers=1,mp_context=multiprocessing.get_context('spawn')) as pool:
                        for case in binding['inputs']:
                            k = tuple(case['key'])
                            if k[0] != task:
                                continue
                            exclusive(args.gpu,policy)
                            live,actions,initial = ev.rollout(env,states,k,case['ref'],policy=policy)
                            require(initial == case['state8'], 'wrong worker state')
                            ev.save_result(path,(live,initial,pool.submit(ev.replay,k,case['ref'],actions)))
                            exclusive(args.gpu,policy)
                finally:
                    env.close()
    rows = [json.loads(r) for r in path.read_bytes().splitlines()]
    doc = dict(plan=binding,rows=rows,ledger=ev.digest_file(path))
    proof = validate(doc,h)
    p.write(out/'complete.json',doc)
    print('verified', h, proof,flush=True)


INPUT_PIN = '0636476d524fa18628d52630061eeeba38039be4376cd06d00ef13cde7147488'
if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--read',type=Path)
    mode.add_argument('--run',action='store_true')
    for name in ('base','training'):
        ap.add_argument('--'+name,type=Path)
    ap.add_argument('--held',type=int,choices=range(3))
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python')
    ap.add_argument('--release')
    a = ap.parse_args()
    if a.check:
        print(digest([plan(h) for h in range(3)]))
    elif a.read:
        print(encode(summary(read(a.read))).decode())
    else:
        run(a)
