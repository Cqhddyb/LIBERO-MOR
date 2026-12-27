"""Recover only missing D1 training files, never a new policy evaluation or new corpus."""
from __future__ import annotations

import argparse
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-030-benchmark-execution'
sys.path[:0] = [str(OLD),*(str(HERE.parent/f'codex-{n}') for n in ('004','003','002','021'))]
import dev_collect as collect
import dev_corpus as corpus
from dev_home import DEV, LAYOUTS, PAIRS, pinned, require, source
from factor_integrity import digest_file

CORPUS = 'b65858f783dfe9682f87455a13de22a7ec45d1f8619e98445bd3b730d9c535d3'
VERSION = 'dev-stage-target-materials-v1'
KEYS = tuple(corpus.assignments('D1'))


def encode(x):
    return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()


def digest(x):
    return sha256(encode(x)).hexdigest()


@lru_cache(None)
def evidence():
    data = json.loads(pinned(OLD/'dev_corpus.json',CORPUS))
    require(corpus.summarize(data['rows'])==data['summary'],'invalid corpus')
    rows = {tuple(x['key']):x for x in data['rows']}
    views = corpus.reference()
    timing = json.loads(pinned(OLD/'dev_home_wait.json',collect.views.WAIT))
    expect = {(r['task'],r['init']):r['layouts'] for r in timing['groups'] if 20<=r['init']<40}
    visible = json.loads(pinned(OLD/'dev_visibility.json',corpus.VIEWS_PIN))
    pixels = {(r['task'],r['init']):r['pixels'] for r in visible['groups'] if 20<=r['init']<40}
    require(len(set(KEYS))==len(KEYS)==120 and len(expect)==len(pixels)==60,'out of scope')
    return {k:(rows[k],views[k],expect[k[:2]][k[2]]['cells'][k[3]],
               pixels[k[:2]][LAYOUTS.index(k[2])]['AB'.index(k[3])]) for k in KEYS}


def allocation(lane):
    require(type(lane) is int and lane in (-1,0,1,2),'invalid lane')
    return KEYS[:2] if lane==-1 else tuple(k for k in KEYS[2:] if k[0]==lane)


def roster(lane):
    keys = allocation(lane)
    items = []
    for k in keys:
        row,view,_,pixels = evidence()[k]
        require(view[0]==row['handover'] and row['cpu'] is True and min(pixels[0])>0,'invalid source')
        items.append(dict(key=list(k),old_record=digest(row),first_rgb=view[1:3],pixels=pixels))
    return dict(version=VERSION,source=CORPUS,lane=lane,items=items)


def read(p):
    raw = p.read_bytes().replace(b'\r\n',b'\n')
    obj = json.loads(raw)
    require(encode(obj)+b'\n'==raw and not p.is_symlink(),'noncanonical receipt')
    return obj


def files(path,k):
    row,view,_,_ = evidence()[k]
    require(not path.is_symlink() and path.is_dir(),'bad training folder')
    for field,pin in row['files'].items():
        require(digest_file(path/(field+'.npy'))==pin,'training array differs: '+field)
    x = np.load(path/'images.npy',allow_pickle=False,mmap_mode='r')
    require(collect.views.digests(x[0])==view[1:3],'camera not bound to previous visibility evidence')
    y = np.load(path/'state.npy',allow_pickle=False,mmap_mode='r')
    require(sha256(y[0].tobytes()).hexdigest()==row['state8'],'worker-state mismatch')


def verify(receipt,lane):
    plan = roster(lane)
    expect = [digest(evidence()[k][0]) for k in allocation(lane)]
    require(encode(receipt)==encode(dict(plan=plan,rendered=expect,replayed=expect)),
            'wrong allocation, record or replay')
    return digest(receipt)


def work(root,lane,cpu):
    keys = allocation(lane)
    plan = roster(lane)
    folder = root/f'lane{lane}'
    if cpu:
        require(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and read(folder/'requested.json')==plan and
                not (folder/'replayed.json').exists(),'unexpected replay')
        (folder/'cpu').mkdir()
    else:
        folder.mkdir()
        collect.save(folder/'requested.json',plan)
    task = keys[0][0]
    require(all(k[0]==task and 20<=k[1]<40 for k in keys),'mixed task')
    if cpu:
        import audit
        name,_,states = source(task)
        env = audit.make_env(name)
    else:
        env,states = collect.views.open_scene(task)
    results = []
    try:
        for k in keys:
            row,ref,expected,_ = evidence()[k]
            path = root/corpus.directory(k)
            if cpu:
                files(path,k)
            else:
                path.mkdir()
            obs,ids,start = collect.views.handover(env,states,*k[:3])
            require(start==ref[0],'handover mismatch')
            if cpu:
                actions = np.load(path/'action.npy',allow_pickle=False)
                _,trace,end = collect.trace(env,ids,k,expected,replay=actions)
                require(read(path/'render.json')==dict(row,cpu=False),'unconfirmed rendering')
            else:
                from OpenGL import GL
                require('RTX 5090' in GL.glGetString(GL.GL_RENDERER).decode() and
                        collect.views.digests(collect.views.tensors(obs))==ref[1:],'camera or renderer drift')
                data,trace,end = collect.trace(env,ids,k,expected,start=obs)
                for field,value in data.items():
                    with (path/(field+'.npy')).open('xb') as out:
                        np.save(out,value,allow_pickle=False)
                files(path,k)
            require(trace==row['trace'] and end==row['terminal'],'motion or terminal mismatch')
            if not cpu:
                collect.save(path/'render.json',dict(row,cpu=False))
            results.append(digest(row))
            print('verified',lane,'cpu' if cpu else 'egl',len(results),flush=True)
    finally:
        env.close()
    collect.save(folder/('replayed.json' if cpu else 'rendered.json'),results)


def execute(root,lane,pin):
    if lane==-1:
        require(pin is None,'unexpected pilot pin')
        root.mkdir()
    else:
        require(verify(read(root/'lane-1'/'receipt.json'),-1)==pin,'pilot verification failed')
        for k in allocation(-1):
            files(root/corpus.directory(k),k)
    work(root,lane,False)
    subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),str(root),'--lane',str(lane),'--replay'],
                   check=True,timeout=900,env={**os.environ,'CUDA_VISIBLE_DEVICES':''})
    folder = root/f'lane{lane}'
    receipt = dict(plan=read(folder/'requested.json'),rendered=read(folder/'rendered.json'),
                   replayed=read(folder/'replayed.json'))
    print('complete',lane,verify(receipt,lane),flush=True)
    collect.save(folder/'receipt.json',receipt)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--lane',type=int,choices=range(-1,3),required=True)
    parser.add_argument('--pin')
    parser.add_argument('--replay',action='store_true')
    args = parser.parse_args()
    require(__debug__,'assertions required')
    if args.replay:
        work(args.root.resolve(),args.lane,True)
    else:
        execute(args.root.resolve(),args.lane,args.pin)
