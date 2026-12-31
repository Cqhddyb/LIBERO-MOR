"""Trusted fixed-tool commissioning. No participant is loaded in this process."""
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
import read378 as audit
from read378 import (HERE, ROOT, PHASES, LIMIT, N, encode, group, lock, need, permit, pin, prior,
                     read, save, sha, task)
import run373 as host
from run373 import sim


def store(path,data):
    with path.open('xb') as dst:
        dst.write(data)


@contextmanager
def scene(folder, i, role, approved=None, replay=False):
    from run213 import engine, Monitor
    job,text = task.generate(i,role)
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


def path(m, role, lateral_um):
    """367's privileged approach. Bind both candidate lanes BEFORE observing a shift."""
    import numpy as np
    from run213 import base, osc
    gap = m.origin[1-role,0] - m.origin[role,0]
    sign = 1 if gap > 0 else -1
    centre,half = m.box(role)
    floor,face = centre[2]-half[2],centre[0]-sign*half[0]
    p0,current = base.tcp(m.env)
    ori = max((osc.DOWN,osc.DOWN@np.diag([-1.,-1.,1.])), key=lambda q:np.trace(q@current.T))
    end,high,low = abs(gap)-.016,.205,.0125
    knots = ((45,-.066,high),(70,-.066,low),(90,-.032,low),(190,end,low),
             (202,end,low),(222,end-.050,low),(255,end-.050,high),(280,end-.050,high))
    t0 = 0
    for t1,offset,z in knots:
        p1 = np.array([face+sign*offset,centre[1],floor+z])
        for t in range(t0+1,t1+1):
            p = p0+(p1-p0)*((t-t0)/(t1-t0))
            if t > task.RETURN:
                p[1] += lateral_um*1e-6 * min(1.,(t-task.RETURN)/(45-task.RETURN))
            yield osc.command((p,ori,1),base.tcp(m.env))
        t0,p0 = t1,p1


def intervene(m, i, event):
    import mujoco as mj
    import numpy as np
    need(m.links()[0] == 0 and not m.links()[3], 'unsafe pre-event contact')
    before = m.state()
    delta = task.shift(i,event)
    time,vel,expected = m.d.time,m.d.qvel.copy(),m.d.qpos.copy()
    for body,dy in zip(m.ids,delta,strict=True):
        joint = int(m.m.body_jntadr[body])
        need(joint>=0 and m.m.body_jntnum[body]==1 and m.m.jnt_type[joint]==int(mj.mjtJoint.mjJNT_FREE),
             'body is not a free joint')
        y = int(m.m.jnt_qposadr[joint])+1
        if dy:
            expected[y] += dy/1e6
            m.d.qpos[y] = expected[y]
    mj.mj_forward(m.m,m.d)
    need(m.d.time==time and np.array_equal(m.d.qvel,vel) and np.array_equal(m.d.qpos,expected)
         and not m.links()[0] and not m.links()[3], 'state drift or unsafe intervention')
    return dict(event_pre=before,event_post=m.state(),offset_um=delta)


def capture(m, renderer):
    t = now()
    state = m.state()
    renderer.update_scene(m.d,camera='agentview')
    pixels = renderer.render().copy()
    need(pixels.shape==(256,256,3) and str(pixels.dtype)=='uint8' and pixels.std()>1 and state==m.state(),
         'missing image or invasive read')
    return pixels.tobytes(),now()-t


def execute(m, start, i, arm, renderer, tape):
    import numpy as np
    role,tool = arm['role'],arm['tool']
    # This direction depends only on the nominal slot of the requested object.
    dy = task.shift(i,task.EVENTS[role+1])[role]
    base = sim.commands(m,'idle') if tool=='idle' else path(m,role,dy if tool=='redirect' else 0)
    chain, trace, images, times = [], {}, [], []
    def source():
        for t in range(N):
            if t in (task.BEFORE,task.RETURN):
                if renderer is not None:
                    rgb,ns = capture(m,renderer)
                    images.append(rgb)
                    times.append(ns)
                if t==task.BEFORE:
                    trace.update(intervene(m,i,arm['event']))
                else:
                    trace['resume'] = m.state()
            u = next(base)
            if tape is not None:
                need(tape[t].tobytes()==u.tobytes(),'tool reproduction mismatch')
                u = tape[t]
            if t==task.RETURN:
                trace['command17'] = sha(u.tobytes())
            yield u
            if t < task.RETURN:
                chain.append([sha(u.tobytes()),m.state()])
                if t+1 in (task.BEFORE,task.RETURN):
                    trace['first'+str(t+1)] = pin(chain)
    t0 = now()
    motion,actions,_ = sim.execute(m,start,arm['key'],None,source())
    elapsed = now()-t0
    need(0 < elapsed < LIMIT and actions.shape==(N,7) and actions.dtype==np.float32,'control deadline or shape')
    return motion,trace,images,times,actions.tobytes(),elapsed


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
        ctx = nullcontext(None) if replay or arm['tool']=='idle' else mj.Renderer(m.m,height=256,width=256)
        with ctx as renderer:
            motion,tr,images,times,actions,elapsed = execute(m,initial,i,arm,renderer,tape)
    if replay:
        need(encode([saved['motion'],saved['trace']])==encode([motion,tr]),'physical replay mismatch')
        return os.getpid(),dict(replayed=pin([motion,tr]),replay_ns=elapsed)
    store(folder/'applied.bin',actions)
    for t,rgb in enumerate(images):
        store(folder/f'f{t}.rgb',rgb)
    return os.getpid(),dict(key=key,motion=motion,trace=tr,images=list(map(sha,images)),capture_ns=times,wall_ns=elapsed)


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
            print('verified',i,arm['event'],arm['role'],arm['tool'],flush=True)
    d = dict(index=i,plan=order['plan'],screens=pair,arms=records)
    result = audit.assess(d,i,order['plan'])
    save(directory/'closed.json',d)
    print('closed',i,result['excluded'],[p['outcome'] for p in result['pairs']],flush=True)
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
                 sha((unit/'task.bddl').read_bytes())==task.generate(i,j)[0]['bddl'],'wrong initial check')
        for a,r in zip(g['arms'],d['arms']):
            unit = directory/a['key']
            need(read(unit/'issued.spent')==read(unit/'replay.spent')==r['key']==a['key'] and
                 read(unit/'confirmed.json')==r and read(unit/'measured.json')==
                 {k:v for k,v in r.items() if k not in ('replayed','replay_ns')} and
                 sha((unit/'task.bddl').read_bytes())==task.generate(i,a['role'])[0]['bddl'] and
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
    root = base/('MOR-378-'+opt.phase+'-'+order['plan'][:12])
    (dispatch if opt.dispatch else publish)(root,order)
