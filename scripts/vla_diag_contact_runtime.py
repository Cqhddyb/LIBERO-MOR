"""Trusted evaluator for complete counted-contact groups. Local CPU profile only."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import gc
from hashlib import sha256
import multiprocessing as mp
import os

from vla_diag_contact_host import (audit, canonical, check_plan, digest, host, host_pin, need, pairs, read,
                                   ref, save, source, verify)
import vla_diag_pair_runtime as rt
import run410 as physical


def measure(folder,s,j,actor,upper_path,skill_path):
    import mujoco as mj
    need(folder.name==j['key']==read(folder/'issued.spent'), 'unissued trial')
    states,raw,signals = [],sha256(),[]
    with physical.scene(folder,s['index'],j['role'],s['screen']['start']) as (m,text,start,obs), ExitStack() as stack:
        def advance(u):
            obs,_,_,_ = m.env.env.step(u)
            states.append(m.state())
            need(abs((float(m.d.time)-m.time)*20-len(states))<1e-6, 'missed physical tick')
            signals.append(m.signals())
            for x in (m.d.xpos[m.ids],m.d.xquat[m.ids],m.d.contact.geom[:m.d.ncon],
                      m.d.contact.pos[:m.d.ncon],m.d.contact.dist[:m.d.ncon]):
                raw.update(x.nbytes.to_bytes(8,'little'))
                raw.update(x.tobytes())
            return obs
        cameras = rt.Cameras(m,stack.enter_context(mj.Renderer(m.m,height=256,width=256)),start)
        def peer(path,role):
            return stack.enter_context(rt.peer(path,actor[role],actor['chunk']))
        upper = peer(upper_path,'upper')
        skill = peer(skill_path,'skill') if skill_path else None
        tape,wall,trace = rt.control(s,obs,advance,cameras,text,actor,upper,skill)
        elapsed = round((float(m.d.time)-m.time)*1e6)
    with (folder/'applied.bin').open('xb') as f:
        f.write(tape)
    trace.update(screen=digest(cameras.screen),commands=host.sha(tape),states=digest(states),raw=raw.hexdigest())
    wait = sum(b['upper_ns']+b['skill_ns'] for b in trace['blocks'])
    row = pairs.record(j,screen=cameras.screen,signals=signals,sim_us=elapsed,wall_ns=wall,wait_ns=wait)
    return row,trace


def replay(folder,s,j,chunk,expected):
    import numpy as np
    need(folder.name==j['key'] and read(folder/'replay.spent')==expected, 'unissued replay')
    raw = (folder/'applied.bin').read_bytes()
    need(host.sha(raw)==expected['commands'], 'different action tape')
    tape = np.frombuffer(raw,'<f4').reshape(s['ticks'],7)
    with physical.scene(folder,s['index'],j['role'],s['screen']['start'],replay=True) as (m,_,start,_):
        motion,_,ns = physical.sim.execute(m,start,j['key'],None,tape)
    motion['delivered'] = [host.sha(a.tobytes()) for a in tape.reshape(-1,chunk,7)]
    need(digest(motion)==expected['motion'], 'unmatched independent replay')
    return dict(replayed=digest(motion),replay_ns=ns)


def invoke(pin,fn,*args):
    need(host_pin()==pin, 'host drift')
    gc.collect()
    try:
        return os.getpid(),fn(*args)
    finally:
        gc.collect()


def dispatch(cat,plan,pin,store,upper,skill):
    check_plan(cat,plan,pin)
    store = store.resolve(strict=True)
    need(store.is_dir() and not store.is_relative_to(host.ROOT), 'need permanent private store outside the repository')
    os.environ.update(physical.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    physical.sim.profile()
    actor = plan['actor']
    starts = {s['id']:s for s in cat['starts']}
    jobs = plan['jobs']
    need(not any((store/j['key']).exists() for j in jobs), 'previously reserved job; never retry')
    batch = rt.reserve(store,'batch-'+pin)
    save(batch/'plan.json',plan)
    # Complete all atomic reservations before any worker starts. Never release partial or uncertain keys.
    folders = [rt.reserve(store,j['key']) for j in jobs]
    ev = dict(plan=pin,records=[],traces=[])
    def guard():
        need(not (store/'STOP').exists() and not (batch/'STOP').exists() and host_pin()==plan['host'] and
             source(upper)==actor['upper'] and (source(skill) if skill else None)==actor['skill'], 'stopped or drift')
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=physical.initialize,
                initargs=(batch,ref.lock()))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as secondary:
        for folder,j in zip(folders,jobs,strict=True):
            guard()
            s = starts[j['quartet']]
            args = folder,s,j
            save(folder/'issued.spent',j['key'])
            one,(row,trace) = primary.submit(invoke,plan['host'],measure,*args,actor,upper,skill).result(timeout=480)
            save(folder/'measured.json',dict(record=row,trace=trace))
            expected = dict(commands=trace['commands'],motion=digest(host.motion(s,row,trace)))
            guard()
            save(folder/'replay.spent',expected)
            two,confirmation = secondary.submit(invoke,plan['host'],replay,*args,actor['chunk'],expected).result(timeout=200)
            need(one!=two, 'same replay process')
            trace.update(confirmation)
            audit(s,actor,j,row,trace)
            save(folder/'trace.json',trace)
            ev['records'].append(row)
            ev['traces'].append(trace)
            print('verified',j['quartet'],j['role'],len(row['signals']),flush=True)
    guard()
    seal = digest(ev)
    result = verify(cat,plan,pin,ev,seal)
    save(batch/'evidence.json',ev)
    save(batch/'result.json',result)
    print(canonical(dict(pin=pin,seal=seal,transport=result['transport'])))
