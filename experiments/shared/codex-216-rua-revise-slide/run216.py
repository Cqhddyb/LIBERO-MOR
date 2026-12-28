"""Privileged CPU control and independent Hybrid playback. No models or task registry."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
from threading import Event

import numpy as np

import card216 as card
from card216 import ARMS, HERE, encode, job, lineage, need, read, save, sha, slide, task
from run213 import Monitor, CommandWindow, base, controls, engine, osc


def initialize(root,plan):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and all(os.environ.get(k)=='1' for k in
         ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS')), 'CPU only')
    folder = root/f'process-{os.getpid()}'
    os.environ['NUMBA_CACHE_DIR'] = str(folder/'numba')
    base.stack(folder)
    need(card.locked()==plan,'changed design')


def withdrawal(m):
    """Retreat from the actual TCP at the first admitted fresh command."""
    _,sign = slide.GOALS[m.j['arm']]
    p,ori = base.tcp(m.env)
    for i in range(1,slide.TICKS-task.CUT+1):
        goal = p + np.array([-.05*sign*min(i/20,1),0.,.19*min(max((i-20)/33,0),1)])
        yield osc.command((goal,ori,1),base.tcp(m.env))


def load(folder, binding):
    tape = np.load(folder/'tape.npy',allow_pickle=False)
    need(tape.dtype==np.float32 and tape.shape==(slide.TICKS,7) and np.isfinite(tape).all() and
         np.max(abs(tape))<=1 and sha(tape.tobytes())==binding,'invalid source tape')
    return tape


def execute(m,raw,start,prior,replay):
    j = m.j
    hybrid = replay is not None
    obj,sign = slide.GOALS[j['goal']]
    geoms = dict(target_geoms=[k for k,v in enumerate(m.geom) if v==obj],
                 left_geoms=[k for k,v in m.finger.items() if v==1],
                 right_geoms=[k for k,v in m.finger.items() if v==2])
    applied,states,rows,contacts,origins,proofs = [],[],[],[],[],[]
    expected = []

    def advance(u):
        need(u.dtype==np.float32 and u.shape==(7,) and u.tobytes()==expected[len(applied)].tobytes(),
             'wrong command at actuator')
        obs,_,_,_ = m.env.env.step(u.copy())
        applied.append(u.copy())
        states.append(m.state())
        rows.append(m.signals())
        centre = m.d.xpos[m.ids[obj]]
        dz = float(centre[2]-m.origin[obj,2])
        contacts.append(task.geometry.from_mujoco(m.d,centre=centre.tolist(),dz=dz,direction=sign,**geoms))
        if len(applied) in card.CUTS:
            proofs.append([len(applied),sha(np.stack(applied).astype('<f4').tobytes()),sha(encode(states))])
        return obs

    host = CommandWindow(j['instruction'],raw,advance,budget=slide.TICKS,wall_ns=slide.WALL_NS)
    initial = current = lineage.stamp(j['key'],j['instruction'])
    source = controls(m) if prior is None else iter(prior)
    pending = None
    while host.tick < slide.TICKS:
        t = host.tick
        if t==task.CUT and len(j['updates'])==2:
            at,message = j['updates'][1]
            need(t==at and message==task.STOP,'unexpected change')
            current = lineage.stamp(j['key'],message,after=t,previous=initial)
            pending = t + (task.DRAIN if j['branch']=='drain' else 0)
        if pending==t:
            source = withdrawal(m)
        # The single fault arm intentionally executes a queued old plan under a fresh ticket.
        origin = initial if pending is None or t<pending else current
        if origin != current:
            need(j['branch']=='drain' and task.CUT<=t<task.CUT+task.DRAIN, 'unexpected stale plan')
        else:
            lineage.require_current(current,origin)
        writer = 'skill' if hybrid and t==130 else 'direct'
        size = 20 if writer=='skill' else 1
        if hybrid:
            expected.extend(replay[t:t+size])
        else:
            expected.append(next(source))
        ticket = host.issue(writer,size,frame=t)
        if hybrid and t==task.CUT:
            need(previous['writer']=='skill' and host.status(spent)==previous,'missing return')
            try:
                host.submit(spent,[expected[t].tolist()])
            except ValueError:
                pass
            else:
                raise ValueError('spent grant executed')
            need(len(applied)==host.tick==t and host.status(ticket)['status']=='waiting','new ticket lost')
        reply = host.submit(ticket,[u.tolist() for u in expected[t:t+size]])
        need(reply==host.status(ticket)==dict(writer=writer,start=t,requested=size,status='completed',
             executed=size,acknowledged=size,wall_reached=False) and len(applied)==host.tick==t+size,
             'unconfirmed action')
        spent,previous = ticket,reply
        if origins and origins[-1][2]==origin:
            origins[-1][1] = host.tick
        else:
            origins.append([t+1,host.tick,origin])
    end = host.availability()
    elapsed = slide.WALL_NS-end['wall_ns_left']
    need(0<elapsed<slide.WALL_NS and not end['can_issue'] and end['physical_ticks_left']==0 and
         len(host.grants)==int(hybrid),'clock or grant mismatch')
    motion = dict(reset=start['reset'],signals=rows,contacts=contacts,prefixes=proofs,origins=origins,
                  sim_us=round(float(m.d.time-m.time)*1e6))
    return motion,np.stack(applied).astype('<f4'),elapsed,host.grants


def validate_native(j,spec):
    need(spec['goal_state']==[j['atoms'][j['goal']]] and len(spec['regions'])==7 and
         ' '.join(spec['language_instruction'])==j['instruction'] and
         spec['objects']=={n:[n+'_1'] for n in j['items']},'native parse mismatch')


def syntax_only():
    """Parse every distinct generated input before reserving a simulator session."""
    from runpy import run_path
    from tempfile import TemporaryDirectory
    parser = HERE.parents[2]/'libero'/'libero'/'envs'/'bddl_utils.py'
    parse = run_path(str(parser))['robosuite_parse_problem']
    seen = set()
    with TemporaryDirectory() as folder:
        for i in range(len(task.STARTS)):
            for g in range(4):
                j,text = job(i,g,'keep')
                path = Path(folder)/(j['bddl']+'.bddl')
                with path.open('xb') as f:
                    f.write(text.encode())
                validate_native(j,parse(str(path)))
                seen.add(j['bddl'])
    need(len(seen)==32,'duplicate inputs')
    print('verified native syntax',len(seen),flush=True)


def session(root,i,arm,branch,mode,approved=None):
    j,text = job(i,arm,branch)
    folder = root/('screen' if mode=='screen' else j['key'])
    path = folder/'task.bddl'
    if mode=='replay':
        need(read(folder/'attempt.json')==j['key'],'wrong parent')
        save(folder/'replay.lock',j['key'])
    else:
        folder.mkdir()
        save(folder/'attempt.json',j['key'] if mode=='direct' else 'screen')
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha(path.read_bytes())==j['bddl'],'task drift')
    from libero.libero.envs.bddl_utils import robosuite_parse_problem
    spec = robosuite_parse_problem(str(path))
    validate_native(j,spec)
    env = engine(path,j['seed'])
    try:
        monitor = Monitor(env,j)
        raw,start = monitor.reset()
        if mode=='screen':
            save(folder/'start.json',start)
            return os.getpid(),start
        need(encode(start)==encode(approved) and card.screen(start),'unmatched reset')
        if mode=='direct':
            prior = None
            if branch in ('flush','drain'):
                parent = job(i,arm,'keep')[0]
                src = root/parent['key']
                original = read(src/'verified.json')
                card.check(parent,original,start)
                prior = load(src,original['motion']['prefixes'][-1][1])
            motion,tape,direct,_ = execute(monitor,raw,start,prior,None)
            with (folder/'tape.npy').open('xb') as f:
                np.save(f,tape,allow_pickle=False)
            result = dict(key=j['key'],motion=motion,direct_ns=direct)
            save(folder/'primary.json',result)
        else:
            need(mode=='replay','unknown operation')
            direct = read(folder/'primary.json')['motion']
            tape = load(folder,direct['prefixes'][-1][1])
            motion,_,hybrid,grants = execute(monitor,raw,start,None,tape)
            need(encode(motion)==encode(direct),'physical divergence')
            result = dict(replayed=sha(encode(motion)),hybrid_ns=hybrid,grant=grants[0],spent_rejected=True)
            save(folder/'replayed.json',result)
        return os.getpid(),result
    finally:
        env.close()


def collect(root,plan,i,primary,verifier,halt):
    need(not halt.is_set(),'stop before reset')
    root.mkdir()
    _,start = primary.submit(session,root,i,-1,'idle','screen').result()
    doc = dict(plan=plan,index=i,screen=start,arms=[])
    print('reset',i,start,flush=True)
    if card.screen(start):
        for arm,branch in ARMS:
            need(not halt.is_set(),'stop before action')
            pid,direct = primary.submit(session,root,i,arm,branch,'direct',start).result()
            cpu,replay = verifier.submit(session,root,i,arm,branch,'replay',start).result()
            need(cpu!=pid,'not independent')
            item = dict(**direct,**replay)
            card.check(job(i,arm,branch)[0],item,start)
            doc['arms'].append(item)
            save(root/item['key']/'verified.json',item)
            print('verified',i,arm,branch,flush=True)
    card.group(i,doc,plan)
    save(root/'group.json',doc)
    return doc


def lane(root,plan,indices,halt):
    cfg = dict(mp_context=mp.get_context('spawn'),max_workers=1,initializer=initialize,initargs=(root,plan))
    with ProcessPoolExecutor(**cfg) as primary, ProcessPoolExecutor(**cfg) as verifier:
        try:
            return {i:collect(root/str(i),plan,i,primary,verifier,halt) for i in indices}
        except BaseException:
            halt.set()
            raise


def run(root,pin):
    plan = card.locked()
    pilot = pin is None
    docs = []
    if not pilot:
        docs.append(read(HERE/'pilot.json.gz',pin))
        pilot_card = card.report(docs,True)
        need(pilot_card['pilot_passed'] and sha(encode(pilot_card))==card.PILOT_CARD,'pilot failed')
    root.mkdir()
    save(root/'assignment.json',dict(plan=plan,pilot=pilot,pin=pin))
    halt = Event()
    if pilot:
        docs.append(lane(root,plan,[0],halt)[0])
    else:
        with ThreadPoolExecutor(max_workers=3) as workers:
            tasks = [workers.submit(lane,root,plan,range(k,len(task.STARTS),3),halt) for k in (1,2,3)]
            results = {i:d for t in tasks for i,d in t.result().items()}
            docs.extend(results[i] for i in range(1,len(task.STARTS)))
    result = card.report(docs,pilot)
    save(root/'verified.json',result)
    print('card',sha(encode(result)),result['pilot_passed'],result['grants'],flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--pilot',action='store_true')
    mode.add_argument('--pin')
    args = ap.parse_args()
    need(args.pilot or args.pin,'pin required')
    need(not args.pilot and args.pin==card.PILOT,'first group sealed; remaining groups only')
    syntax_only()
    run(args.root.resolve(),args.pin)
