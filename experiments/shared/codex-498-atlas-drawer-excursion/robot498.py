"""One-shot qualification. The policy never has access to the privileged drawer monitor."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes
import gzip
from hashlib import sha256
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic, perf_counter_ns as clock, sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
import panel498 as plan
from panel498 import HERE, ROOT, task, digest, need, canonical, read, save, source
from control434 import Drawer, put, resources
from vla_diag_pair_host import sha


def capacity():
    m = (ctypes.c_uint64*8)()
    m[0] = ctypes.sizeof(m)
    need(sys.platform=='win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)),'memory probe failed')
    return m[2]/2**30


def guard(store,root):
    resources(store)
    need(not any(os.path.lexists(k/'STOP') for k in (root,store.parent,ROOT/'.cache',HERE)), 'stop requested')


def movement(m,arm):
    import numpy as np
    from run213 import NEUTRAL, base, osc
    if arm=='idle':
        for _ in range(task.TICKS):
            yield np.asarray(NEUTRAL,dtype='<f4')
        return
    direction = np.array([0.,m.job['side'],0.])
    handle = m.d.geom_xpos[m.handle].copy()
    high = handle - .08*direction + np.array([0.,0.,.145])
    approach = handle - .056*direction
    target = approach + m.job['goal_um']/1e6*direction
    times = [(45,high,1),(90,approach,1),(103,approach,1),(157,target,1),(191,target,1),
             (237,approach,1),(244,approach,1),(270,high,-1),(280,high,-1)]
    begin,at = base.tcp(m.env)[0],0
    for stop,end,grip in times:
        for t in range(at+1,stop+1):
            where = begin + (end-begin)*((t-at)/(stop-at))
            yield osc.command((where,osc.DOWN,grip),base.tcp(m.env))
        at,begin = stop,end


def execute(root,index,arm,key,token):
    import numpy as np
    from run213 import engine,base
    import vla_diag_pair_runtime as rt
    store = root.parent
    folder = store/key
    guard(store,root)
    need(read(folder/'issued.spent')==key,'missing authorization')
    job,text = task.generate(index,int(arm=='eight'))
    path = folder/'input.bddl'
    if token is None:
        put(path,text.encode())
    else:
        need(read(folder/'replay.spent')==token,'replay not authorized')
        raw = (folder/'applied.bin').read_bytes()
        need(sha(raw)==token['commands'],'wrong replay tape')
        tape = np.frombuffer(raw,dtype='<f4').reshape(task.TICKS,7)
    need(sha(path.read_bytes())==job['bddl'],'input drift')
    env = engine(path,job['seed'])
    try:
        m = Drawer(env,job)
        d = m.d
        m.start['proprio'] = digest([sha(np.asarray(x,dtype='<f8').tobytes()) for x in (*base.tcp(env),d.qpos,d.qvel)])
        if token is None:
            screen = rt.sim.pictures(m,m.start)
            controls = movement(m,arm)
        else:
            controls = iter(tape)
        signals,states,contacts,applied = [],[],sha256(),[]
        t0 = clock()
        for t in range(1,task.TICKS+1):
            if t%10==1:
                guard(store,root)
                need(not os.path.lexists(folder/'STOP'),'stopped')
            u = next(controls)
            need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and np.abs(u).max()<=1
                 and clock()-t0<task.WALL,'wrong action or expiry')
            applied.append(u.tobytes())
            env.env.step(u.copy())
            need(abs((float(d.time)-m.time)*20-t)<1e-6,'wrong simulator clock')
            states.append(m.state())
            signals.append(m.signal())
            for x in (d.qpos[m.address],d.xpos[m.butter],d.xquat[m.butter],d.contact.geom[:d.ncon],
                      d.contact.pos[:d.ncon],d.contact.dist[:d.ncon]):
                contacts.update(x.nbytes.to_bytes(8,'little'))
                contacts.update(x.tobytes())
        elapsed = clock()-t0
        need(0<elapsed<task.WALL and next(controls,None) is None,'excess commands or time limit')
        data = b''.join(applied)
        motion = dict(key=key,start=digest(m.start),bddl=job['bddl'],signals=signals,states=digest(states),
                      raw=contacts.hexdigest(),commands=sha(data),sim_us=round((float(d.time)-m.time)*1e6))
        if token is None:
            put(folder/'applied.bin',data)
            return dict(screen=screen,motion=motion,wall_ns=elapsed)
        need(digest(motion)==token['motion'] and data==raw,'independent replay mismatch')
        return dict(replayed=digest(motion),replay_ns=elapsed)
    finally:
        env.close()


def jobs(p,ticket):
    for i in ticket['groups']:
        for arm,k in zip(plan.ARMS,p['groups'][i]['keys'],strict=True):
            yield i,arm,k


def fresh(p,ticket,store):
    root = store/('excursion-'+digest(ticket))
    guard(store,root)
    phase = ticket['phase']
    need(store.is_dir() and not store.is_relative_to(ROOT) and not os.path.lexists(root) and
         all(not os.path.lexists(store/k) for _,_,k in jobs(p,ticket)) and
         all(not os.path.lexists(HERE/(phase+ext)) for ext in ('.json.gz','.seal.json')),'occupied identity')
    return root


def run(p,ticket,store):
    import vla_diag_pair_runtime as rt
    root = fresh(p,ticket,store)
    os.environ.update(rt.sim.platform.environment(store))
    for name in ('ATLAS_POLICY_DEVICE','MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM'):
        os.environ.pop(name,None)
    rt.sim.profile()
    samples = []
    until = monotonic()+420
    while monotonic()<until:
        guard(store,root)
        samples = (samples+[capacity()])[-3:]
        if len(samples)==3 and min(samples)>10:
            break
        sleep(3)
    else:
        raise ValueError('not admitted')
    need(plan.locked()==p and fresh(p,ticket,store)==root,'preflight changed')
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                initargs=(root,rt.sim.locked()))
    print('headroom',samples,flush=True)
    rt.reserve(store,root.name)
    save(root/'issued.spent',ticket)
    owners = {}
    for replay in (False,True):
        guard(store,root)
        need(capacity()>9,'insufficient headroom for worker')
        # Fully shut down the first process before starting the fresh no-camera replay process.
        with ProcessPoolExecutor(**opts) as worker:
            for i,arm,k in jobs(p,ticket):
                guard(store,root)
                need(all(source(ROOT/name)==pin for name,pin in p['sources'].items()),'source drift')
                if not replay:
                    folder = rt.reserve(store,k)
                    save(folder/'issued.spent',k)
                    token = None
                else:
                    folder = store/k
                    primary = read(folder/'measured.json')
                    token = dict(motion=digest(primary['motion']),commands=primary['motion']['commands'])
                    save(folder/'replay.spent',token)
                print('issued','replay' if replay else 'primary',i,arm,flush=True)
                pid,unit = worker.submit(rt.once,p['host'],execute,root,i,arm,k,token).result(timeout=210)
                if not replay:
                    owners[k] = pid
                    save(folder/'measured.json',unit)
                else:
                    need(pid!=owners[k],'same process')
                    save(folder/'pids.json',[owners[k],pid])
                    save(folder/'verified.json',dict(primary,**unit))
                print('returned',i,arm,flush=True)
    doc = dict(release=digest(ticket),groups=[[read(store/k/'verified.json') for k in p['groups'][i]['keys']]
               for i in ticket['groups']])
    report = plan.assess(p,ticket['phase'],doc)
    save(root/'evidence.json',doc)
    save(root/'closed',dict(evidence=digest(doc),report=digest(report)))
    print('closed',digest(doc),flush=True)


def publish(p,ticket,store):
    phase = ticket['phase']
    root = store/('excursion-'+digest(ticket))
    doc = read(root/'evidence.json')
    report = plan.assess(p,phase,doc)
    seal = dict(evidence=digest(doc),report=digest(report))
    need(read(root/'issued.spent')==ticket and read(root/'closed')==seal,'missing closure')
    for i,units in zip(ticket['groups'],doc['groups'],strict=True):
        for j,(k,u) in enumerate(zip(p['groups'][i]['keys'],units,strict=True)):
            m = u['motion']
            folder = store/k
            raw = (folder/'applied.bin').read_bytes()
            need(read(folder/'issued.spent')==k and read(folder/'verified.json')==u and
                 len(set(read(folder/'pids.json')))==2 and
                 read(folder/'measured.json')=={x:u[x] for x in ('motion','screen','wall_ns')} and
                 read(folder/'replay.spent')==dict(motion=digest(m),commands=m['commands']) and
                 sha((folder/'input.bddl').read_bytes())==p['groups'][i]['bddl'][int(j==1)] and
                 len(raw)==280*28 and sha(raw)==m['commands'],'wrong original')
    buf = (canonical(doc)+'\n').encode('ascii')
    need(not any(x in buf for x in (b'\\',b'@',b'/data/',b'D:/',b'GPU-')),'unexpected private data')
    put(HERE/(phase+'.json.gz'),gzip.compress(buf,mtime=0))
    save(HERE/(phase+'.seal.json'),seal)
    print('published',seal,'eligible',plan.check(p,phase)['eligible'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=plan.PHASES)
    parser.add_argument('--pin',required=True)
    parser.add_argument('--store',type=Path,required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    for key in ('preflight','issue','publish'):
        mode.add_argument('--'+key,action='store_true')
    args = parser.parse_args()
    p = plan.locked()
    ticket = plan.permit(p,args.phase)
    need(digest(ticket)==args.pin and ticket==read(HERE/(args.phase+'.release.json')),'unregistered permit')
    store = args.store.resolve(strict=True)
    if args.preflight:
        fresh(p,ticket,store)
        print('unissued',3*len(ticket['groups']))
    elif args.issue:
        run(p,ticket,store)
    else:
        publish(p,ticket,store)
