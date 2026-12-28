"""Read the two existing controller archives, not checkpoints or new actions."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path

import numpy as np

import card215 as card
from card215 import HERE, encode, geometry, low, need, read, save, sha
from run214 import Points, configure, engine, observe, passed, plan187, prior, reduce_points


def initialize(root, plan):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and all(os.environ.get(k)=='1' for k in
         ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS')), 'CPU only')
    folder = root/f'cpu-{os.getpid()}'
    folder.mkdir()
    os.environ['NUMBA_CACHE_DIR'] = str(folder/'numba')
    need(configure(folder) == prior()['stack'] and plan187.verify_assets() ==
         plan187.read(plan187.HERE/'plan.json')['assets'] and card.locked() == plan,'stack or asset drift')


def archive(k, roots):
    j,proof,text,r = card.sources()[k]
    folder = roots[j['policy']]/j['key']
    need(folder.is_dir() and folder.resolve()==folder and encode(read(folder/'receipt.json'))==encode(r)
         and read(folder/'attempt.json')==r['ticket'] and read(folder/'replay.lock')==j['key'] and
         read(folder/'replay.json')==dict(key=j['key'],digest=r['result']['replay']), 'source mismatch')
    tape = np.load(folder/'actions.npy',allow_pickle=False)
    need(tape.shape==(280,7) and tape.dtype==np.float32 and np.isfinite(tape).all() and
         np.max(abs(tape))<=1 and sha(tape.tobytes())==j['commands'], 'wrong archived actions')
    return j,proof,text,r,tape


def one(root, k, roots):
    j,proof,text,ref,tape = archive(k,roots)
    folder = root/j['observation']
    folder.mkdir()
    save(folder/'observation.lock',j)
    path = folder/'generated.bddl'
    with path.open('xb') as f:
        f.write(text.encode())
    need(sha(path.read_bytes())==j['task'], 'task drift')
    env = engine(path,proof['seed'])
    try:
        start = observe(env,low.SCENES[proof['scene']],proof['seed'])
        need(passed(start) and all(start[n]==proof[n] for n in ('trace','end')) and
             abs(float(env.env.workspace_offset[2])-proof['offset'])<1e-6, 'reset mismatch')
        sensor = Points(env,j['target'])
        args = dict(target_geoms=sorted(sensor.geom),left_geoms=[a for a,b in sensor.finger.items() if b==1],
                    right_geoms=[a for a,b in sensor.finger.items() if b==2])
        points, states, samples = [], [], []
        for u in tape:
            env.env.step(u.copy())
            state = np.asarray(env.get_sim_state(),dtype='<f8')
            need(np.isfinite(state).all() and not sensor.d.warning.number.any(), 'simulator warning')
            states.append(sha(state.tobytes()))
            frame = sensor.capture()
            row = geometry.from_mujoco(sensor.d,centre=frame[0],dz=frame[1],**args)
            need(row==reduce_points(frame,None),'reader mismatch')
            points.append(frame)
            samples.append(row)
        need(states[-1]==ref['result']['physical']['end'],'end-state drift')
        doc = dict(slot=k,observation=j['observation'],commands=sha(tape.tobytes()),states=sha(encode(states)),
                   points=sha(encode(points)),samples=samples)
        save(folder/'points.json',points)
        card.check(k,doc)
        save(folder/'verified.json',doc)
        print('verified',k,sha(encode(doc)),flush=True)
        return doc
    finally:
        env.close()


def run(root, roots, pin):
    plan = card.locked()
    pilot = pin is None
    docs = []
    if not pilot:
        docs = read(HERE/'pilot.json.gz',pin)
        card.report(docs,True)
    ids = list(range(8) if pilot else range(8,320))
    for k in ids:
        archive(k,roots)
    root.mkdir()
    save(root/'assignment.json',dict(plan=plan,indices=ids,pilot=pin))
    with ProcessPoolExecutor(max_workers=8,mp_context=mp.get_context('spawn'),
                             initializer=initialize,initargs=(root,plan)) as pool:
        for start in range(0,len(ids),8):
            group = ids[start:start+8]
            futures = [pool.submit(one,root,k,roots) for k in group]
            rows = [f.result() for f in futures]
            card.paired([card.check(k,row) for k,row in zip(group,rows,strict=True)])
            save(root/f'group-{group[0]//8}.json',sha(encode(rows)))
            docs.extend(rows)
    result = card.report(docs,pilot)
    save(root/'verified.json',result)
    print('card',sha(encode(result)),flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--molmo',type=Path,required=True)
    ap.add_argument('--tbd',type=Path,required=True)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--pilot',action='store_true')
    mode.add_argument('--pin')
    args = ap.parse_args()
    need(args.pilot or args.pin,'pin required')
    root = args.root.resolve()
    roots = {n:p.resolve(strict=True) for n,p in zip(card.SOURCES,(args.molmo,args.tbd),strict=True)}
    need(len(set(roots.values()))==2 and all(not (p.is_relative_to(root) or root.is_relative_to(p))
         for p in roots.values()),'overlap')
    run(root,roots,args.pin)
