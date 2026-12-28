"""Read only existing generated task tapes. No controller import is used to choose an action."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
import sys

import numpy as np

import card214 as card
from card214 import HERE, encode, geometry, low, need, read, save, sha
from native_reset import configure, engine, observe, passed
from reset_census import prior
from run213 import Monitor
sys.path.insert(0,str(HERE.parent/'codex-187-atlas-low-workspaces'))
import plan187


def initialize(root,plan):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and all(os.environ.get(k)=='1' for k in
         ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS')), 'CPU only')
    folder = root/f'process-{os.getpid()}'
    folder.mkdir()
    os.environ['NUMBA_CACHE_DIR'] = str(folder/'numba')
    need(configure(folder) == prior()['stack'] and plan187.verify_assets() ==
         plan187.read(plan187.HERE/'plan.json')['assets'] and card.locked() == plan,'stack or asset drift')


def archive(k, pushes, carries):
    j,original,text,receipt = card.parents()[k]
    is_slide = j['source'] == 'slide'
    root = (pushes if is_slide else carries)/j['key']
    need(root.is_dir() and root.resolve() == root, 'parent path')
    raw = read(root/('verified.json' if is_slide else 'receipt.json'))
    need(encode(raw) == encode(receipt), 'foreign receipt')
    tape = np.load(root/('tape.npy' if is_slide else 'actions.npy'),allow_pickle=False)
    need(tape.dtype == np.float32 and tape.shape == (j['length'],7) and np.isfinite(tape).all()
         and np.max(abs(tape)) <= 1 and sha(tape.tobytes()) == j['commands'], 'foreign tape')
    return j, original, text, raw, tape


class Points:
    def __init__(self, env, name):
        self.m, self.d = m,d = env.sim.model._model,env.sim.data._data
        self.body = int(env.env.obj_body_id[name+'_1'])
        self.z = float(d.xpos[self.body,2])
        self.geom = {g for g,b in enumerate(m.geom_bodyid) if m.body_weldid[b] == self.body}
        important = env.env.robots[0].gripper.important_geoms
        self.finger = {m.geom(n).id:bit for key, bit in (('left_finger',1),('right_finger',2)) for n in important[key]}
        need(self.geom and self.geom.isdisjoint(self.finger) and set(self.finger.values()) == {1,2}, 'owners')

    def capture(self):
        d = self.d
        entries = []
        for i in range(d.ncon):
            c = d.contact[i]
            a,b = map(int,c.geom)
            if a in self.finger and b in self.geom:
                side,facing = self.finger[a],1
            elif b in self.finger and a in self.geom:
                side,facing = self.finger[b],-1
            else:
                continue
            entries.append([side,facing,c.pos.tolist(),c.frame[:3].tolist()])
        return [d.xipos[self.body].tolist(),float(d.xpos[self.body,2])-self.z,entries]


def reduce_points(points, direction):
    centre,dz,raw = points
    contacts = []
    for side,order,p,n in raw:
        need(type(order) is int and order in (1,-1), 'missing geom order')
        contacts.append((side,p,[order*x for x in n]))
    return geometry.sample(contacts,centre=centre,dz=dz,direction=direction)


def one(root, k, pushes, carries, halt):
    need(not halt.is_set(), 'stopped before observation')
    j,original,text,receipt,tape = archive(k,pushes,carries)
    folder = root/j['observation']
    folder.mkdir()
    save(folder/'observation.lock',j)
    path = folder/'generated.bddl'
    with path.open('xb') as f:
        f.write(text.encode())
    need(sha(path.read_bytes()) == j['task'], 'task bytes')
    env = engine(path,j['seed'])
    try:
        if j['source'] == 'slide':
            monitor = Monitor(env,original)
            _,handover = monitor.reset()
            need(encode(handover) == encode(read(card.S/'pilot.json.gz',card.SLIDE)['screen']), 'slide reset')
        else:
            monitor = None
            handover = observe(env,low.SCENES[original['scene']],j['seed'])
            need(passed(handover) and all(handover[n] == original[n] for n in ('trace','end')), 'carry reset')
        sampler = Points(env,j['target'])
        states, points = [], []
        for t,u in enumerate(tape):
            env.env.step(u.copy())
            state = np.asarray(env.get_sim_state(),dtype='<f8')
            need(np.isfinite(state).all() and not sampler.d.warning.number.any(), 'simulator warning')
            states.append(sha(state.tobytes()))
            if t < 280:
                points.append(sampler.capture())
            if monitor:
                need(monitor.signals() == receipt['motion']['signals'][t], 'old slide signal drift')
        doc = dict(slot=k, observation=j['observation'], states=sha(encode(states)), commands=sha(tape.tobytes()),
                   points=sha(encode(points)), samples=[reduce_points(p,j['direction']) for p in points])
        save(folder/'points.json',points)
        card.check(k,doc)
        save(folder/'verified.json',doc)
        print('verified',k,sha(encode(doc)),flush=True)
        return doc
    finally:
        env.close()


def run(root,pushes,carries,pin):
    plan = card.locked()
    pilot = pin is None
    prior_docs = [] if pilot else read(HERE/'pilot.json.gz',pin)
    if prior_docs:
        card.report(prior_docs,True)
    need(pilot or len(prior_docs)==3, 'pilot required')
    ids = list(range(3) if pilot else range(3,45))
    for k in ids:
        archive(k,pushes,carries)
    root.mkdir()
    save(root/'assignment.json',dict(plan=plan,indices=ids,pilot=pin))
    ctx = mp.get_context('spawn')
    docs = prior_docs.copy()
    with ctx.Manager() as manager:
        halt = manager.Event()
        size = 1 if pilot else 3
        with ProcessPoolExecutor(max_workers=size,mp_context=ctx,initializer=initialize,initargs=(root,plan)) as pool:
            for a in range(0,len(ids),size):
                futures = [pool.submit(one,root,k,pushes,carries,halt) for k in ids[a:a+size]]
                try:
                    docs.extend(f.result() for f in futures)
                except BaseException:
                    halt.set()
                    raise
    result = card.report(docs,pilot)
    save(root/'verified.json',result)
    print('card',sha(encode(result)),flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--slides',type=Path,required=True)
    ap.add_argument('--carries',type=Path,required=True)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--pilot',action='store_true')
    mode.add_argument('--pin')
    args = ap.parse_args()
    need(args.pilot or args.pin,'pin required')
    run(args.root.resolve(),args.slides.resolve(strict=True),args.carries.resolve(strict=True),args.pin)
