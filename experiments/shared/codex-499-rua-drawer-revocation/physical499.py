"""One-shot organizer for updated drawer requests. Not a model or an online latency benchmark."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
from hashlib import sha256
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic, perf_counter_ns as clock, sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bank499 as bank
from bank499 import HERE, ROOT, CUT, STOP, canonical, task, need, read, save, sha, digest, wire
import robot498 as base
from robot498 import put, capacity, Drawer
from run_isolated498 import raw_group


def guard(store, root):
    base.guard(store,root)
    need(not os.path.lexists(HERE/'STOP'), 'experiment stop requested')


def match(raw, j, m, window):
    """Check the actual received bytes, separately from the origins reported by the control loop."""
    rx = j['rx']
    tape = (m/'applied.bin').read_bytes()
    need(len(raw) == len(tape) == 280*28 and sha(raw) == rx['source'] and
         tape[:CUT*28] == raw[:CUT*28] and raw != tape, 'changed primary or repeated reference')
    for t, (_,writer,_,code) in enumerate(window['received'], CUT):
        applied, source = tape[t*28:t*28+28], raw[t*28:t*28+28]
        need(code == sha(applied), 'command receipt mismatch')
        if t < STOP-1:
            need(window['pending'][t-CUT] == sha(source), 'wrong pending action')
        if writer == 'skill':
            need(applied == source, 'old buffer mismatch')
        elif writer == 'hold':
            need(applied == b'\0'*24 + raw[CUT*28-4:CUT*28], 'wrong grip or hold')
    t = CUT+rx['lag']
    need(tape[t*28:t*28+28] != raw[t*28:t*28+28], 'first direct action unchanged')
    return sha(tape)


def direct(m, job, after, handle):
    import numpy as np
    from run213 import base as arm, osc
    side = np.array([0.,m.job['side'],0.])
    high = handle - .08*side + np.array([0.,0.,.145])
    approach = handle - .056*side
    goal = approach + job['rx']['goal_um']/1e6*side
    knots = [(157,goal,1),(191,goal,1),(237,approach,1),(244,approach,1),(270,high,-1),(280,high,-1)]
    last = arm.tcp(m.env)[0]
    for end, target, grip in knots:
        for t in range(after+1,end+1):
            point = last + (target-last)*((t-after)/(end-after))
            yield osc.command((point,osc.DOWN,grip),arm.tcp(m.env))
        last,after = target,end


def select(m, j, tape, window):
    """A queued skill, a scripted revoke and one of five preassigned receiver behaviors."""
    import numpy as np
    handle = m.d.geom_xpos[m.handle].copy()
    for cmd in tape[:CUT]:
        yield 'skill',0,cmd
    pending = list(tape[CUT:STOP-1])
    window.update(version=wire.VERSION,after=CUT,ack_after=CUT,stop=STOP,old_epoch=0,
                  pending=[sha(cmd.tobytes()) for cmd in pending],received=[])
    rx = j['rx']
    if rx['mode'] == 'stale':
        for cmd in pending[:rx['lag']]:
            yield 'skill',0,cmd
    else:
        pending.clear()
        hold = np.zeros(7,dtype='<f4')
        hold[-1] = tape[CUT-1,-1]
        for _ in range(rx['lag']):
            yield 'hold',None,hold
    pending.clear()
    for cmd in direct(m,j,CUT+rx['lag'],handle):
        yield 'direct',1,cmd


def execute(root, j, replay):
    import numpy as np
    from run213 import base as arm, engine
    import vla_diag_pair_runtime as rt
    store = root.parent
    key, reset, second = bank.identities(j)
    folder = store/key
    guard(store,root)
    need(read(folder/'issued.spent') == j and read(store/reset/'owner') == key,'no ticket')
    spec, text = task.generate(j['index'],j['old'])
    path = folder/'input.bddl'
    if replay is None:
        put(path,text.encode())
        raw = (folder/'sent.bin').read_bytes()
        need(sha(raw) == j['rx']['source'], 'wrong outgoing skill')
    else:
        need(read(store/second/'owner') == key and read(folder/'replay.spent') == replay, 'no replay ticket')
        raw = (folder/'applied.bin').read_bytes()
        need(sha(raw) == replay['commands'],'wrong execution tape')
    need(sha(path.read_bytes()) == j['bddl'] == spec['bddl'], 'wrong request')
    tape = np.frombuffer(raw,'<f4').reshape(280,7)
    env = engine(path,spec['seed'])
    try:
        m = Drawer(env,spec)
        d = m.d
        m.start['proprio'] = digest([sha(np.asarray(x,dtype='<f8').tobytes()) for x in (*arm.tcp(env),d.qpos,d.qvel)])
        window = {}
        if replay is None:
            before = clock()
            screen = digest(rt.sim.pictures(m,m.start))
            camera_ns = clock()-before
            need(screen == j['screen'], 'handover mismatch')
            controls = select(m,j,tape,window)
        else:
            controls = ((None,None,cmd) for cmd in tape)
        states, signals, applied, contacts = [], [], [], sha256()
        then = clock()
        for t in range(1,281):
            if t%10 == 1:
                guard(store,root)
                need(not os.path.lexists(folder/'STOP'), 'manual stop')
            owner, epoch, cmd = next(controls)
            need(cmd.shape == (7,) and cmd.dtype == np.float32 and np.isfinite(cmd).all() and
                 np.abs(cmd).max() <= 1 and clock()-then < task.WALL, 'invalid command or budget')
            sent = cmd.copy()
            blob = sent.tobytes()
            env.env.step(sent)
            need(abs((float(d.time)-m.time)*20-t) < 1e-6, 'wrong clock')
            applied.append(blob)
            if replay is None and CUT < t <= STOP:
                window['received'].append([t,owner,epoch,sha(blob)])
            states.append(m.state())
            signals.append(m.signal())
            for val in (d.qpos[m.address],d.xpos[m.butter],d.xquat[m.butter],d.contact.geom[:d.ncon],
                        d.contact.pos[:d.ncon],d.contact.dist[:d.ncon]):
                contacts.update(val.nbytes.to_bytes(8,'little'))
                contacts.update(val.tobytes())
            if t == CUT:
                prefix = digest([sha(b''.join(applied)),digest(states),digest(signals),contacts.hexdigest()])
        elapsed = clock()-then
        need(0 < elapsed < task.WALL and next(controls,None) is None, 'extra or late controls')
        output = b''.join(applied)
        motion = dict(key=key,start=digest(m.start),bddl=spec['bddl'],states=digest(states),signals=signals,
                      commands=sha(output),raw=contacts.hexdigest(),prefix=prefix,sim_us=round((float(d.time)-m.time)*1e6))
        if replay is not None:
            need(output == raw and digest(motion) == replay['motion'], 'replay mismatch')
            return dict(replayed=digest(motion),replay_ns=elapsed)
        put(folder/'applied.bin',output)
        need(match(raw,j,folder,window) == motion['commands'], 'applied tape changed')
        return dict(motion=motion,window=window,screen=screen,camera_ns=camera_ns,wall_ns=elapsed)
    finally:
        env.close()


def preflight(p, g, roots, phase):
    need(len(roots) == len(set(roots)) == 33 and all(x.is_dir() and x.resolve(strict=True) == x and
         not x.is_relative_to(ROOT) and x.parent == roots[0].parent for x in roots), 'invalid store inventory')
    for i, units in g.items():
        raw_group(bank.old.panel.locked()['groups'][i],roots,dict(index=i,units=units))
    ticket = bank.ticket(p,g,phase)
    name = 'batch-'+digest(ticket)
    root = roots[0]/name
    guard(roots[0],root)
    todo = p['jobs'] if phase == 'pilot' else bank.jobs(p,phase)
    need(not any(os.path.lexists(x/k) for x in roots for k in ['STOP',name,*bank.keys(todo)]) and
         not any(os.path.lexists(HERE/(phase+ext)) for ext in ('.json.gz','.seal.json')), 'occupied or stopped')
    return root,ticket


def run(p, g, roots, phase, ticket):
    import vla_diag_pair_runtime as rt
    store = roots[0]
    root = store/('batch-'+digest(ticket))
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    samples = []
    until = monotonic()+420
    while monotonic() < until:
        guard(store,root)
        samples = (samples+[capacity()])[-3:]
        if len(samples) == 3 and min(samples)>10:
            break
        sleep(3)
    else:
        raise ValueError('not admitted')
    need(bank.locked() == (p,g) and preflight(p,g,roots,phase) == (root,ticket), 'changed preflight')
    print('admission',samples,flush=True)
    rt.reserve(store,root.name)
    save(root/'issued.spent', ticket)
    for replay in (False,True):
        guard(store,root)
        need(capacity()>9,'worker capacity')
        with ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context('spawn'), initializer=rt.sim.initialize,
                                 initargs=(root,rt.sim.locked())) as worker:
            for n,j in enumerate(bank.jobs(p,phase),1):
                guard(store,root)
                need(bank.sources() == p['sources'] and not any(os.path.lexists(x/'STOP') for x in roots), 'stop or drift')
                key, reset, second = bank.identities(j)
                folder = store/key
                if not replay:
                    need(not any(os.path.lexists(x/k) for x in roots for k in (key,reset,second)), 'already issued')
                    rt.reserve(store,key)
                    save(folder/'issued.spent',j)
                    save(rt.reserve(store,reset)/'owner',key)
                    orig = g[j['index']][j['old']]['motion']['key']
                    put(folder/'sent.bin',(store/orig/'applied.bin').read_bytes())
                    token = None
                else:
                    need(not any(os.path.lexists(x/second) for x in roots), 'replay already issued')
                    save(rt.reserve(store,second)/'owner',key)
                    a = read(folder/'primary.json')
                    token = dict(motion=digest(a['motion']),commands=a['motion']['commands'])
                    save(folder/'replay.spent',token)
                print('issued','replay' if replay else 'primary',n,flush=True)
                pid,u = worker.submit(rt.once, p['host'], execute, root, j, token).result(timeout=210)
                if replay:
                    need(pid != read(folder/'primary.pid'), 'same process')
                    save(folder/'replay.pid',pid)
                    save(folder/'verified.json',dict(a,**u))
                else:
                    save(folder/'primary.pid',pid)
                    save(folder/'primary.json',u)
                print('returned',n,flush=True)
    doc = dict(ticket=digest(ticket),units=[read(store/j['key']/'verified.json') for j in bank.jobs(p,phase)])
    report = bank.verify(p,g,phase,doc)
    save(root/'evidence.json',doc)
    save(root/'closed',dict(evidence=digest(doc),report=digest(report)))
    print('closed',digest(doc))


def publish(p,g,roots,phase,ticket):
    store = roots[0]
    root = store/('batch-'+digest(ticket))
    doc = read(root/'evidence.json')
    report = bank.verify(p,g,phase,doc)
    seal = dict(evidence=digest(doc),report=digest(report))
    need(read(root/'issued.spent') == ticket and read(root/'closed') == seal, 'not closed')
    for j,u in zip(bank.jobs(p,phase),doc['units'],strict=True):
        key,reset,second = bank.identities(j)
        folder = store/key
        for k in (key,reset,second):
            need([r for r in roots if os.path.lexists(r/k)] == [store] and (store/k).resolve(strict=True) == store/k,
                 'ambiguous identity')
        m = u['motion']
        need(read(folder/'issued.spent') == j and read(store/reset/'owner') == key == read(store/second/'owner') and
             read(folder/'primary.pid') != read(folder/'replay.pid') and read(folder/'verified.json') == u and
             read(folder/'primary.json') == {k:v for k,v in u.items() if k not in ('replay_ns','replayed')} and
             read(folder/'replay.spent') == dict(motion=digest(m), commands=m['commands']) and
             sha((folder/'input.bddl').read_bytes()) == j['bddl'] and
             match((folder/'sent.bin').read_bytes(), j, folder, u['window']) == m['commands'], 'bad original')
    buf = (canonical(doc)+'\n').encode('ascii')
    need(not any(x in buf for x in (b'\\',b'@',b'/data/',b'D:/',b'GPU-')), 'unexpected private data')
    put(HERE/(phase+'.json.gz'),gzip.compress(buf,mtime=0))
    save(HERE/(phase+'.seal.json'),seal)
    print('published',seal)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase',choices=bank.PHASES)
    cli.add_argument('action',choices=('freeze','release','preflight','issue','publish'))
    cli.add_argument('--roots',required=True,type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    roots = [Path(x).resolve(strict=True) for x in read(args.roots)]
    phase = args.phase
    if args.action == 'freeze':
        need(phase == 'pilot','can only freeze the full design')
        g = bank.original()
        p = bank.design(g)
        preflight(p,g,roots,phase)
        save(HERE/'plan.json',p)
    p,g = bank.locked()
    ticket = bank.ticket(p,g,phase)
    if args.action != 'publish':
        preflight(p,g,roots,phase)
    if args.action in ('freeze','release'):
        save(HERE/(phase+'.release.json'),ticket)
    else:
        need(ticket == read(HERE/(phase+'.release.json')) and digest(ticket) == args.pin, 'unknown grant')
        if args.action == 'issue':
            run(p,g,roots,phase,ticket)
        if args.action == 'publish':
            publish(p,g,roots,phase,ticket)
    print(phase,args.action,'plan',digest(p),'permit',digest(ticket))
