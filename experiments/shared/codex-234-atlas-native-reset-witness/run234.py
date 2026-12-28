"""CPU-only geometric witnesses on the reset and handover bytes of 233, not the old 031 bytes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
import multiprocessing
import os
from pathlib import Path
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent / 'codex-189-atlas-low-robot-witness'))
import run189 as base
from run189 import bank, need, encode, read, save, sha, w

PLAN = 'f9312c5c39307589c6705551061e077829e2e6de50377373b40bd79e6a624c88'
# Contiguous groups of complete starts after removing the four pilot starts.
SIZES = (8, 80, 80, 80, 82)


@lru_cache(None)
def locked():
    plan = read(HERE / 'plan.json')
    need(sha(encode(plan))==PLAN and plan['controller']==sha(encode(base.LOCK)), 'changed plan or control')
    for name, pin in base.LOCK.items():
        need(sha((base.OLD/name).read_bytes().replace(b'\r\n',b'\n'))==pin, 'changed code: '+name)
    jobs = plan['jobs']
    need(len(jobs)==sum(SIZES)==len({j['key'] for j in jobs})==len({j['request'] for j in jobs}) and
         len({j['start'] for j in jobs})==165 and w.STEPS==560, 'wrong roster')
    for a,b in zip(jobs[::2],jobs[1::2],strict=True):
        need(all(a[k]==b[k] for k in ('scene','init','start','seed','trace','end','native_input')) and
             (a['goal'],b['goal'])==tuple(w.BRANCHES),'mismatched assignments')
        for j in (a,b):
            t,_ = bank.SCENES[j['scene']].compile(j['init'],j['goal'])
            need((t['start_id'],t['request_id'],t['seed'],t['bddl_sha256'],t['semantic_id'])==
                 (j['start'],j['request'],j['seed'],j['bddl'],j['semantic']) and
                 j['key']==w.identity(j,j['goal'])!=j['old'], 'wrong task or reused controller ticket')
    return plan


@lru_cache(None)
def ids(part):
    need(type(part) is int and 0<=part<len(SIZES), 'unknown shard')
    plan = locked()
    chosen = set(plan['pilot_starts'])
    order = [i for flag in (True,False) for i,j in enumerate(plan['jobs']) if (j['start'] in chosen)==flag]
    start = sum(SIZES[:part])
    return tuple(order[start:start+SIZES[part]])


def job(i):
    need(type(i) is int and 0<=i<330,'unknown control')
    return locked()['jobs'][i]


def ticket(i):
    return dict(plan=PLAN, slot=i, key=job(i)['key'])


def inspect(i, r):
    j = job(i)
    need(set(r)=={'ticket','trace','end','physical','replay'} and encode(r['ticket'])==encode(ticket(i))
         and r['trace']==j['trace'] and r['end']==j['end'] and r['replay']==sha(encode(r['physical'])),
         'different slot, handover or replay')
    return w.score(j['goal'],r['physical'])


def verify_part(part, docs):
    need(type(docs) is list and len(docs)==SIZES[part], 'partial batch')
    for i,row in zip(ids(part),docs,strict=True):
        inspect(i,row)
    return sha(encode(docs))


def handover(j, folder, replay):
    scene = bank.SCENES[j['scene']]
    file, seed = base.g.admission.task_file(scene,j['init'],j['goal'],folder,existing=replay)
    need(seed==j['seed'] and sha(file.read_bytes())==j['bddl'], 'mismatched episode file')
    env = base.engine(file,seed)
    try:
        state = base.observe(env,scene,seed)
        need(base.passed(state) and all(j[k]==state[k] for k in ('trace','end')), 'wrong native reset bytes')
        return env, state, scene
    except BaseException:
        env.close()
        raise


def execute(args):
    root,i,replay = args
    j = job(i)
    path = root / j['key']
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='', 'CPU only')
    if replay:
        need(read(path / 'ticket.json')==ticket(i), 'wrong replay source')
        save(path / 'replay.lock',ticket(i))
    else:
        path.mkdir()
        save(path / 'ticket.json',ticket(i))
    env = None
    try:
        env,state,scene = handover(j,path,replay)
        tape = np.load(path/'actions.npy',allow_pickle=False) if replay else None
        physics, actions = w.episode(env,scene,j['goal'],tape)
        w.score(j['goal'],physics)
        observed = dict(ticket=ticket(i), trace=state['trace'], end=state['end'], physical=physics)
        if not replay:
            with (path/'actions.npy').open('xb') as f:
                np.save(f, actions, allow_pickle=False)
            save(path / 'primary.json',observed)
            return j['key']
        need(tape.dtype==np.float32 and tape.shape==(560,7) and actions.tobytes()==tape.tobytes()
             and encode(observed)==encode(read(path/'primary.json')), 'non-identical playback')
        result = dict(observed,replay=sha(encode(physics)))
        inspect(i,result)
        save(path / 'receipt.json',result)
        return result
    except BaseException:
        (path / 'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
    finally:
        if env is not None:
            env.close()
        gc.collect()


def run(root, part, workers, pilot):
    order = ids(part)
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 1<=workers<=8,'CPU only')
    if part==0:
        need(pilot is None,'pilot cannot inherit a pin')
        root.mkdir()
    else:
        need(pilot and verify_part(0,read(root/'batch0.json'))==pilot,'unapproved pilot')
        for k in range(part):
            docs = read(root/f'batch{k}.json')
            verify_part(k,docs)
            for i, row in zip(ids(k),docs,strict=True):
                need(encode(read(root/job(i)['key']/'receipt.json'))==encode(row),'changed previous receipt')
    session = root/f'part{part}'
    session.mkdir()
    need(base.configure(session)==locked()['stack'] and base.g.p.verify_assets()==locked()['assets'],
         'different simulator stack or assets')
    w.geo.jaw.verify_robot()
    need(not any((root/job(i)['key']).exists() for i in order),'uncertain or duplicate ticket')
    save(session/'issued.json',[ticket(i) for i in order])
    for replay in (False, True):
        results = []
        # Separate processes for verification; no in-memory simulator state crosses the two phases.
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
            for start in range(0,len(order),workers):
                batch = order[start:start+workers]
                payloads = [(root,i,replay) for i in batch]
                for i, result in zip(batch,pool.map(execute,payloads),strict=True):
                    results.append(result)
                    print('REPLAY' if replay else 'PRIMARY',i,flush=True)
        if not replay:
            need(results==[job(i)['key'] for i in order],'wrong issue order')
    pin = verify_part(part,results)
    save(root/f'batch{part}.json',results)
    print('SEALED',part,pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--part',type=int,required=True)
    ap.add_argument('--workers',type=int,default=4)
    ap.add_argument('--pilot')
    run(**vars(ap.parse_args()))
