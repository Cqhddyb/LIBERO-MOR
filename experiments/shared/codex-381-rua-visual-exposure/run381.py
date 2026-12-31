"""16-step calibration prefixes only. No evaluation frames or terminal outcomes."""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
import gc
import gzip
import multiprocessing as mp
import os
from pathlib import Path
import sys
from threading import Event
from time import perf_counter_ns as now

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read381 as audit
from read381 import (HERE, ROOT, PHASES, LIMIT, N, encode, group, lock, need, permit, pin, prior,
                     read, save, sha, generate)
import run378 as original
import run373 as host
from run373 import sim


def store(path,data):
    with path.open('xb') as dst:
        dst.write(data)


@contextmanager
def scene(folder, i, role, approved=None, replay=False):
    from run213 import engine, Monitor
    job,text = generate(i,role)
    path = folder/'task.bddl'
    if not replay:
        store(path,text.encode())
    need(sha(path.read_bytes())==job['bddl'],'wrong BDDL')
    env = engine(path,job['seed'])
    try:
        need(not env.env.use_camera_obs and env.env.action_dim==7,'wrong camera or command interface')
        prior.check_spec(job,env.env.parsed_problem)
        m = Monitor(env,job)
        _,start = m.reset()
        x,y = m.origin[1,:2]-m.origin[0,:2]
        start.update(gap_um=round(float(x)*1e6),side_um=round(abs(float(y))*1e6),end=m.state())
        need(approved is None or encode(approved)==encode(start),'unmatched reset')
        yield m, start
    finally:
        env.close()


def prefix(m, start, i, arm, renderer, tape):
    import numpy as np
    from hashlib import sha256
    t0 = now()
    commands = original.path(m,arm['role'],0)
    images,times,signals,states,applied = [],[],[],[],[]
    raw = sha256()
    for tick in range(1,N+1):
        u = next(commands)
        need(u.dtype==np.float32 and u.shape==(7,) and np.isfinite(u).all() and np.abs(u).max()<=1,
             'malformed action')
        if tape is not None:
            need(tape[tick-1].tobytes()==u.tobytes(),'command reproduction mismatch')
            u = tape[tick-1]
        need(now()-t0<LIMIT,'late action')
        data = u.tobytes()
        m.env.env.step(u.copy())
        applied.append(data)
        need(abs((float(m.d.time)-m.time)*20-tick)<1e-6,'time drift')
        states.append(m.state())
        signals.append(m.signals())
        for arr in (m.d.xpos[m.ids],m.d.xquat[m.ids],m.d.contact.geom[:m.d.ncon],
                    m.d.contact.pos[:m.d.ncon],m.d.contact.dist[:m.d.ncon]):
            raw.update(arr.nbytes.to_bytes(8,'little'))
            raw.update(arr.tobytes())
        if tick in (12,16) and renderer is not None:
            rgb,ns = original.capture(m,renderer)
            images.append(rgb)
            times.append(ns)
        if tick==12:
            first = pin([states,sha(b''.join(applied)),raw.hexdigest()])
            delta = original.intervene(m,audit.direction(i),arm['event'])
    actions = b''.join(applied)
    motion = dict(key=arm['key'],start=pin(start),states=pin(states),commands=sha(actions),raw=raw.hexdigest(),
                  signals=signals,first12=first,sim_us=round((float(m.d.time)-m.time)*1e6),**delta)
    return motion,images,times,actions,now()-t0


def record(folder,i,role,arm=None,start=None,replay=False):
    import mujoco as mj
    import numpy as np
    if arm is None:
        need(not replay and read(folder/'issued.spent')==group(i)['requests'][role],'unissued screen')
        with scene(folder,i,role) as (m,initial):
            return sim.pictures(m,initial)
    key = arm['key']
    need(folder.name==read(folder/'issued.spent')==key and arm in group(i)['arms'] and role==arm['role'],
         'unissued arm')
    tape = None
    if replay:
        need(read(folder/'replay.spent')==key,'unissued replay')
        saved = read(folder/'measured.json')
        data = (folder/'applied.bin').read_bytes()
        need(sha(data)==saved['motion']['commands'],'changed command tape')
        tape = np.frombuffer(data,dtype='<f4').reshape(N,7)
    with scene(folder,i,role,start,replay) as (m,initial):
        ctx = nullcontext(None) if replay else mj.Renderer(m.m,height=256,width=256)
        with ctx as renderer:
            motion,images,times,actions,elapsed = prefix(m,initial,i,arm,renderer,tape)
    if replay:
        need(encode(saved['motion'])==encode(motion),'physical replay mismatch')
        return os.getpid(),dict(replayed=pin(motion),replay_ns=elapsed)
    store(folder/'applied.bin',actions)
    for t,rgb in enumerate(images):
        store(folder/f'f{t}.rgb',rgb)
    return os.getpid(),dict(key=key,motion=motion,images=list(map(sha,images)),capture_ns=times,wall_ns=elapsed)


def run(*args):
    gc.collect()
    try:
        return record(*args)
    finally:
        gc.collect()


def collect(root,i,order,primary,verifier,stop):
    def guard():
        need(not stop.is_set() and not (root/'STOP').exists() and read(HERE/'release.json')==order and
             lock()==order['plan'],'halt or drift')
    guard()
    g = group(i)
    directory = root/str(i)
    directory.mkdir()
    pair,records = [],[]
    for j in (0,1):
        guard()
        unit = directory/str(j)
        unit.mkdir()
        save(unit/'issued.spent',g['requests'][j])
        pic = primary.submit(run,unit,i,j).result(timeout=180)
        save(unit/'screen.json',pic)
        pair.append(pic)
    if not prior.screen(pair):
        for arm in g['arms']:
            guard()
            key = arm['key']
            unit = directory/key
            unit.mkdir()
            args = (unit,i,arm['role'],arm,pair[0]['start'])
            save(unit/'issued.spent',key)
            pid,row = primary.submit(run,*args,False).result(timeout=240)
            save(unit/'measured.json',row)
            guard()
            save(unit/'replay.spent',key)
            other,replay = verifier.submit(run,*args,True).result(timeout=240)
            need(pid!=other,'same process')
            row.update(replay)
            audit.check_arm(row,arm,i,pair[0]['start'])
            save(unit/'confirmed.json',row)
            records.append(row)
            print('verified',i,arm['event'],arm['role'],flush=True)
    d = dict(index=i,plan=order['plan'],screens=pair,arms=records)
    result = audit.assess(d,i,order['plan'])
    save(directory/'closed.json',d)
    print('closed',i,result['excluded'],result['examples'],flush=True)
    return d


def lane(root,ids,order,stop):
    cfg = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=host.initialize,initargs=(root,))
    with ProcessPoolExecutor(**cfg) as primary, ProcessPoolExecutor(**cfg) as verifier:
        try:
            return [collect(root,i,order,primary,verifier,stop) for i in ids]
        except BaseException:
            stop.set()
            raise


def dispatch(root,order):
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',order)
    ids,stop = PHASES[order['phase']],Event()
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(lane,root,ids[k::2],order,stop) for k in range(2)]
        items = {r['index']:r for job in jobs for r in job.result()}
    need(order==permit(order['phase'])==read(HERE/'release.json'),'final drift')
    result = audit.summary([items[i] for i in ids],ids,order['plan'])
    save(root/'complete.json',result)
    print('closed',pin(result),result['gate'])


def publish(root,order):
    need(read(root/'reserved.json')==order,'reservation mismatch')
    phase = order['phase']
    rows = []
    for i in PHASES[phase]:
        directory = root/str(i)
        d = read(directory/'closed.json')
        g = group(i)
        need({p.name for p in directory.iterdir()}=={'0','1','closed.json',*(r['key'] for r in d['arms'])},
             'unexpected run or missing evidence')
        for j,s in enumerate(d['screens']):
            unit = directory/str(j)
            need(read(unit/'issued.spent')==g['requests'][j] and read(unit/'screen.json')==s and
                 sha((unit/'task.bddl').read_bytes())==generate(i,j)[0]['bddl'],'wrong initial check')
        for a,r in zip(g['arms'],d['arms']):
            unit = directory/a['key']
            need(read(unit/'issued.spent')==read(unit/'replay.spent')==r['key']==a['key'] and
                 read(unit/'confirmed.json')==r and read(unit/'measured.json')==
                 {k:v for k,v in r.items() if k not in ('replayed','replay_ns')} and
                 sha((unit/'task.bddl').read_bytes())==generate(i,a['role'])[0]['bddl'] and
                 sha((unit/'applied.bin').read_bytes())==r['motion']['commands'] and
                 [sha((unit/f'f{n}.rgb').read_bytes()) for n in range(len(r['images']))]==r['images'],'wrong raw record')
        rows.append(d)
    summary = audit.summary(rows,PHASES[phase],order['plan'])
    need(encode(summary)==encode(read(root/'complete.json')),'changed results')
    with (HERE/(phase+'.json.gz')).open('xb') as dst:
        dst.write(gzip.compress(encode(dict(records=rows,summary=summary))+b'\n',mtime=0))
    print(pin(audit.verify(phase)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dispatch',type=Path)
    mode.add_argument('--publish',type=Path)
    cli.add_argument('phase',choices=PHASES)
    opt = cli.parse_args()
    base = (opt.dispatch or opt.publish).resolve()
    order = permit(opt.phase)
    need(read(HERE/'release.json')==order and base.is_dir() and not base.is_relative_to(ROOT) and
         not (HERE/(opt.phase+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(),'closed')
    root = base/('MOR-381-'+opt.phase+'-'+order['plan'][:12])
    (dispatch if opt.dispatch else publish)(root,order)
