"""One independent router invocation and one terminal skill grant per episode.

Only the answer selects the slot. Test features for the public check are computed
AFTER actuation, never passed to the controller. Originals stay in private custody.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns as clock

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read501 as bank
from read501 import HERE, ROOT, canonical, digest, fit, need, read, save, sha, source, task, v


def route(raw,text,front):
    then = clock()
    need(b'\n' not in text and len(front)==fit.learner.SIZE,'invalid request')
    with TemporaryDirectory() as cwd, ThreadPoolExecutor(max_workers=1) as pool, sp.Popen(
            fit.command('route'),env=fit.subenv(),cwd=cwd,stdin=sp.PIPE,stdout=sp.PIPE) as proc:
        def warm():
            proc.stdin.write(raw)
            proc.stdin.flush()
            return proc.stdout.readline(64)
        def ask():
            proc.stdin.write(text+b'\n'+front)
            proc.stdin.close()
            return proc.stdout.readline(512)
        try:
            need(pool.submit(warm).result(timeout=30)==b'ready\n','worker not ready')
            start = clock()
            line = pool.submit(ask).result(timeout=30)
            wait = clock()-start
            a = json.loads(line)
            need(line==fit.learner.encode(a) and set(a)=={'margin','side'} and type(a['side']) is int and
                 type(a['margin']) is int and a['side']==(1 if a['margin']>0 else -1) and
                 proc.wait(timeout=15)==0 and proc.stdout.read(1)==b'', 'invalid response or unclosed pipe')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    return a,dict(setup_ns=start-then,wait_ns=wait)


def handoff(host,source,check):
    """One 280-tick delegation, 280 individually acknowledged feedback commands."""
    acks = []
    with host.delegate(280,frame=0) as lease:
        for t in range(280):
            check(t)
            need(host.tick==t and host.owner=='skill','owner changed')
            u = next(source)
            acks.append(host.submit([u.tolist()],frame=t,lease=lease))
            need(acks[-1]==dict(start=t,end=t+1,remaining=279-t,writer='skill'),'wrong acknowledgment')
        need(next(source,None) is None and host.owner=='closed' and host.events==bank.EVENTS,'failed handback')
    return host.events,digest(acks)


def motor(m,side):
    # A trusted, geometry-assisted tool. No requested noun or target index enters this API.
    need(type(side) is int and side in (-1,1),'unknown slot')
    larger = int(m.origin[1,1]>m.origin[0,1])
    obj = larger if side==1 else 1-larger
    return v.skill.commands(m,2*obj)


def live(root,folder,j,m,start,obs,model):
    import numpy as np
    from vla_diag_rua_hybrid import Hybrid
    before = clock()
    front,screen,sign = v.camera(m,start)
    measured = clock()-before
    v.skill.put(folder/'front.bin',front)
    save(folder/'screen.json',screen)
    need(digest(screen)==j['screen'] and sha(front)==j['front'] and j['first_sign']==sign,'wrong first view')
    word = m.j['instruction']
    answer,elapsed = route(model,word.encode(),front)
    packet = digest([j['weights'],sha(word.encode()),sha(front)])
    save(folder/'order.json',dict(packet=packet,answer=answer))
    elapsed['camera_ns'] = measured
    then = clock()
    streams,applied,states,signals,raw = [],[],[],[],sha256()
    def check(t):
        if t%10==0:
            v.guard(root.parent,root)
            need(not os.path.lexists(folder/'STOP'),'stopped')
        need(clock()-before<task.WALL_NS,'expired before command')
    def advance(cmd):
        need(cmd.dtype==np.float32 and cmd.shape==(7,) and cmd.tobytes()==streams[len(applied)] and
             clock()-before<task.WALL_NS,'invalid receiver command')
        applied.append(cmd.tobytes())
        obs,_,_,_ = m.env.env.step(cmd.copy())
        need(abs((float(m.d.time)-m.time)*20-len(applied))<1e-6,'simulation clock')
        states.append(m.state())
        signals.append(m.signals())
        for x in (m.d.xpos[m.ids],m.d.xquat[m.ids],m.d.contact.geom[:m.d.ncon],
                  m.d.contact.pos[:m.d.ncon],m.d.contact.dist[:m.d.ncon]):
            raw.update(x.nbytes.to_bytes(8,'little'))
            raw.update(x.tobytes())
        return obs
    def propose():
        for u in motor(m,answer['side']):
            streams.append(u.tobytes())
            yield u
    host = Hybrid(word,obs,advance,budget=280)
    grants,acks = handoff(host,propose(),check)
    end = clock()
    elapsed.update(control_ns=end-then,wall_ns=end-before)
    need(streams==applied and len(applied)==280 and elapsed['wall_ns']<task.WALL_NS,'transport mismatch')
    tape = b''.join(applied)
    v.skill.put(folder/'applied.bin',tape)
    mtn = dict(key=j['key'],start=digest(start),signals=signals,raw=raw.hexdigest(),states=digest(states),
               sim_us=round((float(m.d.time)-m.time)*1e6),commands=sha(tape))
    return dict(motion=mtn,grants=grants,acks=acks,answer=answer,packet=packet,screen=digest(screen),elapsed=elapsed)


def execute(root,j,token):
    import numpy as np
    from run213 import engine
    import vla_diag_pair_runtime as rt
    store = root.parent
    key,reset,replay = bank.keyset(j)
    folder = store/key
    v.guard(store,root)
    need(read(folder/'issued.spent')==j and read(store/reset/'owner')==key,'no primary ticket')
    spec,text = task.generate(j['index'],2*j['slot'])
    path = folder/'input.bddl'
    if token is None:
        v.skill.put(path,text.encode())
        model = (store/j['asset']/'private.model').read_bytes()
        need(sha(model)==j['weights'],'incorrect weights')
    else:
        need(read(store/replay/'owner')==key and read(folder/'replay.spent')==token,'wrong replay')
        raw = (folder/'applied.bin').read_bytes()
        need(sha(raw)==token['commands'],'damaged tape')
        tape = np.frombuffer(raw,dtype='<f4').reshape(280,7)
    need(sha(path.read_bytes())==j['bddl'] and spec['request']==j['request'],'changed BDDL')
    env = engine(path,spec['seed'])
    try:
        v.ref.check_spec(spec,env.env.parsed_problem)
        need(not env.env.use_camera_obs and env.env.action_dim==7,'unexpected I/O')
        m,start,obs = v.skill.monitor(env,spec)
        if token is None:
            return live(root,folder,j,m,start,obs,model)
        def replay_actions():
            for i,u in enumerate(tape):
                if i%10==0:
                    v.guard(store,root)
                    need(not os.path.lexists(folder/'STOP'),'stopped')
                yield u
        motion,applied,elapsed = rt.sim.execute(m,start,key,'selected',replay_actions())
        need(digest(motion)==token['motion'] and applied.tobytes()==raw,'replay divergence')
        return dict(replayed=digest(motion),replay_ns=elapsed)
    finally:
        env.close()


def products(train,front):
    import numpy as np
    a = np.frombuffer(train,dtype=np.uint8).reshape(32,fit.learner.SIZE)
    b = np.frombuffer(front,dtype=np.uint8).astype(np.int64)
    return [int(b @ row.astype(np.int64)) for row in a]


def material(data,roots):
    d,doc,_ = data
    fit.originals(d,doc,roots)
    return b''.join(v.originals(v.locked(),roots,read(HERE/'views.json')))


def preflight(p,data,roots,phase):
    t = bank.release(p,data,phase)
    root = roots[0]/('batch-'+digest(t))
    v.guard(roots[0],root)
    material(data,roots)
    todo = p['jobs'] if phase=='pilot' else bank.jobs(p,phase)
    keys = [k for j in todo for k in bank.keyset(j)]
    need(not any(os.path.lexists(r/k) for r in roots for k in ['STOP',root.name,*keys]) and
         not any(os.path.lexists(HERE/(phase+ext)) for ext in ('.json.gz','.seal.json')),'occupied packet or stop')
    return root,t


def run(p,data,roots,phase,t):
    import vla_diag_pair_runtime as rt
    store = roots[0]
    root = store/('batch-'+digest(t))
    v.ready(roots,root)
    need(bank.locked()[0]==p and preflight(p,data,roots,phase)==(root,t),'changed preflight')
    rt.reserve(store,root.name)
    save(root/'issued.spent',t)
    jobs = bank.jobs(p,phase)
    train = material(data,roots)
    for lo in range(0,len(jobs),16):
        for replay in (False,True):
            v.guard(store,root)
            need(v.capacity()>9,'insufficient worker capacity')
            with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                                     initargs=(root,rt.sim.locked())) as worker:
                for n,j in enumerate(jobs[lo:lo+16],lo+1):
                    v.guard(store,root)
                    need(bank.sources()==p['sources'] and not any(os.path.lexists(r/'STOP') for r in roots),'stop or drift')
                    key,reset,again = bank.keyset(j)
                    folder = store/key
                    if not replay:
                        need(not any(os.path.lexists(r/k) for r in roots for k in (key,reset,again)), 'key spent')
                        rt.reserve(store,key)
                        save(folder/'issued.spent',j)
                        save(rt.reserve(store,reset)/'owner',key)
                        token = None
                    else:
                        need(not any(os.path.lexists(r/again) for r in roots),'replay spent')
                        save(rt.reserve(store,again)/'owner',key)
                        first = read(folder/'primary.json')
                        m = first['motion']
                        token = dict(commands=m['commands'],motion=digest(m))
                        save(folder/'replay.spent',token)
                    print('issued', 'replay' if replay else 'primary', n,flush=True)
                    pid,out = worker.submit(rt.once,p['host'],execute,root,j,token).result(timeout=210)
                    if replay:
                        need(pid!=read(folder/'primary.pid'),'same replay process')
                        save(folder/'replay.pid',pid)
                        save(folder/'verified.json',dict(first,**out))
                    else:
                        save(folder/'primary.pid',pid)
                        front = (folder/'front.bin').read_bytes()
                        need(sha(front)==j['front'],'changed front')
                        out['cross'] = products(train,front)
                        save(folder/'primary.json',out)
                    print('returned',n,flush=True)
    doc = dict(ticket=digest(t),units=[read(store/j['key']/'verified.json') for j in jobs])
    result = bank.verify(p,data,phase,doc)
    save(root/'evidence.json',doc)
    save(root/'closed',dict(evidence=digest(doc),report=digest(result)))
    print('closed',digest(doc))


def publish(p,data,roots,phase,t):
    import numpy as np
    store = roots[0]
    root = store/('batch-'+digest(t))
    train = material(data,roots)
    doc = read(root/'evidence.json')
    result = bank.verify(p,data,phase,doc)
    seal = dict(evidence=digest(doc),report=digest(result))
    need(read(root/'issued.spent')==t and read(root/'closed')==seal,'unsealed batch')
    x = np.frombuffer(train,np.uint8).reshape(32,-1)
    for j,u in zip(bank.jobs(p,phase),doc['units'],strict=True):
        key,reset,replay = bank.keyset(j)
        for k in (key,reset,replay):
            need([r for r in roots if os.path.lexists(r/k)]==[store] and (store/k).resolve(strict=True)==store/k,
                 'ambiguous owner')
        folder = store/key
        front = (folder/'front.bin').read_bytes()
        y = np.frombuffer(front,np.uint8).astype(np.int64)
        cross = [int((y*row).sum()) for row in x]
        m = u['motion']
        need(read(folder/'issued.spent')==j and read(store/reset/'owner')==key==read(store/replay/'owner') and
             read(folder/'primary.pid')!=read(folder/'replay.pid') and read(folder/'verified.json')==u and
             read(folder/'primary.json')=={k:z for k,z in u.items() if k not in ('replay_ns','replayed')} and
             read(folder/'replay.spent')==dict(commands=m['commands'],motion=digest(m)) and
             read(folder/'order.json')==dict(packet=u['packet'],answer=u['answer']) and
             digest(read(folder/'screen.json'))==j['screen'] and sha(front)==j['front'] and u['cross']==cross and
             sha((folder/'input.bddl').read_bytes())==j['bddl'] and sha((folder/'applied.bin').read_bytes())==m['commands'],
             'original evidence mismatch')
    buf = (canonical(doc)+'\n').encode('ascii')
    need(not any(s in buf for s in (b'\\',b'@',b'/data/',b'D:/',b'GPU-')),'private data')
    v.skill.put(HERE/(phase+'.json.gz'),gzip.compress(buf,mtime=0))
    save(HERE/(phase+'.seal.json'),seal)
    print('published',seal)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase',choices=bank.PHASES)
    cli.add_argument('action',choices=('freeze','release','preflight','issue','publish'))
    cli.add_argument('--roots',required=True,type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    roots = v.inventory(args.roots)
    phase = args.phase
    if args.action=='freeze':
        need(phase=='pilot','not a pilot')
        p,data = bank.design()
        preflight(p,data,roots,phase)
        save(HERE/'plan.json',p)
    p,data = bank.locked()
    t = bank.release(p,data,phase)
    if args.action!='publish':
        preflight(p,data,roots,phase)
    if args.action in ('freeze','release'):
        save(HERE/(phase+'.release.json'),t)
    else:
        need(t==read(HERE/(phase+'.release.json')) and digest(t)==args.pin,'wrong authorization')
        if args.action=='issue':
            run(p,data,roots,phase,t)
        if args.action=='publish':
            publish(p,data,roots,phase,t)
    print(phase,args.action,'plan',digest(p),'permit',digest(t))
