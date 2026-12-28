"""New reference motions only. CPU-only, independent verifier and no policy inputs."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager
import multiprocessing as mp
import os
from pathlib import Path
from threading import Event
import numpy as np

import card218 as c
from card218 import encode, job, need, read, save, sha
import run216 as engine


def setup(folder):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and all(os.environ.get(k)=='1' for k in
         ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS')),'CPU required')
    folder.mkdir()
    os.environ['NUMBA_CACHE_DIR'] = str(folder/'numba')
    gate = engine.base.g
    need(gate.configure(folder)==gate.prior()['stack'] and gate.verify_assets()==124,'wrong stack or assets')


def syntax():
    from runpy import run_path
    from tempfile import TemporaryDirectory
    parse = run_path(str(c.HERE.parents[2]/'libero/libero/envs/bddl_utils.py'))['robosuite_parse_problem']
    with TemporaryDirectory() as folder:
        for i in range(len(c.panel.STARTS)):
            for g in range(4):
                j,text = job(i,g,'keep')
                path = Path(folder)/(j['bddl']+'.bddl')
                with path.open('xb') as f:
                    f.write(text.encode())
                engine.validate_native(j,parse(str(path)))
    print('native inputs',4*len(c.panel.STARTS),flush=True)


@contextmanager
def open_scene(folder,j,text):
    from libero.libero.envs.bddl_utils import robosuite_parse_problem
    path = folder/'task.bddl'
    if not path.exists():
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha(path.read_bytes())==j['bddl'],'wrong input')
    engine.validate_native(j,robosuite_parse_problem(str(path)))
    env = engine.engine(path,j['seed'])
    try:
        monitor = engine.Monitor(env,j)
        yield monitor,*monitor.reset()
    finally:
        env.close()


def initial(root,plan):
    setup(root/f'cpu-{os.getpid()}')
    need(c.locked()==plan,'plan changed')


def session(root,i,g,b,mode,approved=None):
    j,text = job(i,g,b)
    folder = root/('reset' if mode=='screen' else j['key'])
    if mode=='replay':
        need(read(folder/'attempt.json')==j['key'],'wrong action')
        save(folder/'replay.lock',j['key'])
    else:
        folder.mkdir()
        save(folder/'attempt.json','screen' if mode=='screen' else j['key'])
    with open_scene(folder,j,text) as (m,raw,start):
        if mode=='screen':
            need(start['reset'] not in c.historical(),'historical state')
            save(folder/'start.json',start)
            return os.getpid(),start
        need(encode(start)==encode(approved) and c.old.screen(start),'wrong initial state')
        if mode=='direct':
            prior = None
            if b=='flush':
                parent = job(i,g,'keep')[0]
                src = root/parent['key']
                ref = read(src/'verified.json')
                c.old.check(parent,ref,start)
                prior = engine.load(src,ref['motion']['prefixes'][-1][1])
            motion,tape,ns,_ = engine.execute(m,raw,start,prior,None)
            with (folder/'tape.npy').open('xb') as f:
                np.save(f,tape,allow_pickle=False)
            record = dict(key=j['key'],motion=motion,direct_ns=ns)
            save(folder/'primary.json',record)
        else:
            need(mode=='replay','unknown pass')
            source = read(folder/'primary.json')['motion']
            tape = engine.load(folder,source['prefixes'][-1][1])
            motion,_,ns,grants = engine.execute(m,raw,start,None,tape)
            need(encode(source)==encode(motion),'different playback')
            record = dict(replayed=sha(encode(motion)),hybrid_ns=ns,grant=grants[0],spent_rejected=True)
            save(folder/'replayed.json',record)
        return os.getpid(),record


def collect(root,plan,i,primary,verifier,halt):
    need(not halt.is_set(),'interrupted')
    root.mkdir()
    _,screen = primary.submit(session,root,i,0,'keep','screen').result()
    out = dict(plan=plan,index=i,screen=screen,arms=[])
    if c.old.screen(screen):
        for g,b in c.ARMS:
            need(not halt.is_set(),'stop before issuing')
            pid,a = primary.submit(session,root,i,g,b,'direct',screen).result()
            other,v = verifier.submit(session,root,i,g,b,'replay',screen).result()
            need(pid!=other,'same process')
            row = dict(**a,**v)
            c.old.check(job(i,g,b)[0],row,screen)
            save(root/row['key']/'verified.json',row)
            out['arms'].append(row)
            print('verified',i,g,b,flush=True)
    c.group(i,out)
    save(root/'group.json',out)
    return out


def lane(root,plan,indices,halt):
    cfg = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=initial,initargs=(root,plan))
    with ProcessPoolExecutor(**cfg) as primary,ProcessPoolExecutor(**cfg) as verifier:
        try:
            return {i:collect(root/str(i),plan,i,primary,verifier,halt) for i in indices}
        except BaseException:
            halt.set()
            raise


def run(root,pin):
    plan = c.locked()
    pilot = pin is None
    docs = []
    if not pilot:
        need(pin==c.PILOT and len(pin)==64,'wrong pilot')
        docs,meta = c.load(True)
        need(meta['pilot_passed'],'pilot not accepted')
    root.mkdir()
    save(root/'assignment.json',dict(plan=plan,pilot=pilot,pin=pin))
    halt = Event()
    if pilot:
        docs = list(lane(root,plan,[0,1],halt).values())
    else:
        with ThreadPoolExecutor(max_workers=3) as pool:
            tasks = [pool.submit(lane,root,plan,range(k,16,3),halt) for k in (2,3,4)]
            rows = {i:d for t in tasks for i,d in t.result().items()}
            docs.extend(rows[i] for i in range(2,16))
    result = c.report(docs,pilot)
    save(root/'complete.json',result)
    print('complete',sha(encode(result)),result['pilot_passed'],flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--pilot',action='store_true')
    mode.add_argument('--pin')
    a = ap.parse_args()
    need((a.pilot and c.PILOT is None) or (a.pin and a.pin==c.PILOT),'closed or wrong reference stage')
    syntax()
    run(a.root,a.pin)
