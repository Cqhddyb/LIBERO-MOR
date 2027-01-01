"""Qualification host, separate from any visual policy. CPU only; one-shot issue."""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from contextlib import contextmanager
import gc
import gzip
import multiprocessing as mp
import os
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read410 as audit
from read410 import (ARMS, HERE, PHASES, ROOT, check_spec, encode, group, lock, need, BASE, permit, pin,
                     read, save, sha, task)
import run367 as sim



def initialize(root,seal):
    need(lock() == seal, 'worker source drift')
    os.environ.update(sim.platform.environment(root))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.initialize(root,BASE)


@contextmanager
def scene(folder,i,role,approved=None,replay=False):
    from run213 import engine,Monitor
    import numpy as np
    from run213 import base

    class ContactMonitor(Monitor):
        def signals(self):
            touch,pads,table,inter = self.links()
            support = sum(1<<i for i,s in enumerate(table) if s & self.supports[i])
            xyz = self.d.xpos[self.ids]-self.origin
            rot = self.d.xquat[self.ids]
            cosine = abs((rot*self.q0).sum(-1))/(np.linalg.norm(rot,axis=-1)*np.linalg.norm(self.q0,axis=-1))
            angle = np.degrees(2*np.arccos(np.clip(cosine,0,1)))
            data = np.column_stack((xyz*1e6,angle*1000))
            need(np.isfinite(data).all(),'invalid pose')
            height = round(float(base.tcp(self.env)[0][2]-self.top)*1e6)
            return np.rint(data).astype('int64').ravel().tolist()+[touch,pads,support,self.nominal(),int(inter),height]

    job,text = task.generate(i,role)
    path = folder/'task.bddl'
    if not replay:
        with path.open('xb') as dst:
            dst.write(text.encode())
    need(sha(path.read_bytes())==job['bddl'],'wrong BDDL')
    env = engine(path,job['seed'])
    try:
        need(not env.env.use_camera_obs and env.env.action_dim==7,'undeclared camera or command')
        check_spec(job,env.env.parsed_problem)
        m = ContactMonitor(env,job)
        raw,start = m.reset()
        m.q0 = m.d.xquat[m.ids].copy()
        m.top = max((sum(m.box(j)))[2] for j in (0,1))
        start.update(end=m.state())
        need(approved is None or encode(approved)==encode(start),'unmatched reset')
        yield m,job['instruction'],start,raw
    finally:
        env.close()


def commands(m,role,arm):
    """Qualification only. Initial collision top and finger contact are privileged."""
    import numpy as np
    from run213 import base,osc
    if arm=='idle':
        yield from sim.commands(m,'idle')
        return
    obj = role//2
    centre,half = m.box(obj)
    top = centre.copy()
    top[2] += half[2]
    p0,ori = base.tcp(m.env)
    goal = max((osc.DOWN,osc.DOWN@np.diag([-1.,-1.,1.])),key=lambda q:np.trace(q@ori.T))
    high = top.copy()
    high[2] = m.top+.135
    near = top+osc.Z*.035
    for t in range(1,281):
        if t<=45:
            target = p0+(high-p0)*(t/45)
        elif t<=70:
            target = high+(near-high)*((t-45)/25)
        elif 146<=t<=180 and role%2:
            target = high+(near-high)*((t-145)/35)
        elif 71<=t<=120 or (role%2 and 181<=t<=230):
            if t in (71,181):
                dz = .035
            if not m.links()[1] & (3<<(2*obj)):
                dz = max(-.005,dz-.001)
            target = top+osc.Z*dz
        elif 121<=t<=145 or (role%2 and 231<=t<=255):
            j = t-(120 if t<=145 else 230)
            target = top+osc.Z*dz
            target += (high-target)*(j/25)
        else:
            target = high
        yield osc.command((target,goal,1),base.tcp(m.env))


def record(folder,i,role,arm,start,replay):
    import numpy as np
    if arm is None:
        need(not replay and read(folder/'issued.spent')==group(i)['requests'][role],'screen not authorized')
        with scene(folder,i,role) as (m,_,measured,_):
            return sim.pictures(m,measured)
    key = group(i)['keys'][ARMS.index(arm)]
    need(folder.name==read(folder/'issued.spent')==key and role==ARMS.index(arm)%4,'wrong control')
    tape = None
    if replay:
        need(read(folder/'replay.spent')==key,'unauthorized replay')
        tape = np.frombuffer((folder/'applied.bin').read_bytes(),dtype='<f4').reshape(task.TICKS,7)
        saved = read(folder/'measured.json')
        need(sha(tape.tobytes())==saved['motion']['commands'],'different commands')
    with scene(folder,i,role,start,replay) as (m,_,initial,_):
        source = tape if replay else commands(m,role,arm)
        motion,applied,ns = sim.execute(m,initial,key,arm,source)
    if replay:
        need(encode(saved['motion'])==encode(motion),'physical replay mismatch')
        return os.getpid(),dict(replayed=pin(motion),replay_ns=ns)
    with (folder/'applied.bin').open('xb') as dst:
        dst.write(applied.tobytes())
    return os.getpid(),dict(key=key,motion=motion,wall_ns=ns)


def run(*args):
    gc.collect()
    try:
        return record(*args)
    finally:
        gc.collect()


def collect(root,i,order,primary,verifier,stop):
    def guard():
        need(not stop.is_set() and not (root/'STOP').exists() and read(HERE/(order['phase']+'.release.json'))==order and
             lock()==order['plan'],'halt or drift')
    guard()
    g = group(i)
    directory = root/str(i)
    directory.mkdir()
    pair,records = [],[]
    for j in range(4):
        guard()
        unit = directory/str(j)
        unit.mkdir()
        save(unit/'issued.spent',g['requests'][j])
        pic = primary.submit(run,unit,i,j,None,None,False).result(timeout=180)
        save(unit/'screen.json',pic)
        pair.append(pic)
    if not audit.screen(pair):
        for n,arm in enumerate(ARMS):
            guard()
            role = n%4
            key = g['keys'][n]
            unit = directory/key
            unit.mkdir()
            args = (unit,i,role,arm,pair[0]['start'])
            save(unit/'issued.spent',key)
            pid,row = primary.submit(run,*args,False).result(timeout=240)
            save(unit/'measured.json',row)
            guard()
            save(unit/'replay.spent',key)
            other,replay = verifier.submit(run,*args,True).result(timeout=240)
            need(pid!=other,'same process')
            row.update(replay)
            audit.recount_arm(row,key,pair[0]['start'],arm)
            save(unit/'confirmed.json',row)
            records.append(row)
    d = dict(index=i,plan=order['plan'],screens=pair,arms=records)
    result = audit.assess(d,i,order['plan'])
    save(directory/'closed.json',d)
    print('closed',i,result['status'],result['excluded'],[x['strict'] for x in result['own']],flush=True)
    return d


def lane(root,ids,order,stop):
    cfg = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=initialize,initargs=(root,order['plan']))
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
    need(order==permit(order['phase'])==read(HERE/(order['phase']+'.release.json')),'final drift')
    result = audit.summary([items[i] for i in ids],ids,order['plan'])
    save(root/'complete.json',result)
    print('closed',pin(result),result['status'])


def publish(root,order):
    need(read(root/'reserved.json')==order,'reservation mismatch')
    phase = order['phase']
    rows = []
    for i in PHASES[phase]:
        directory = root/str(i)
        d = read(directory/'closed.json')
        g = group(i)
        need({p.name for p in directory.iterdir()}=={'0','1','2','3','closed.json',*(r['key'] for r in d['arms'])},
             'unexpected run or missing evidence')
        for j,s in enumerate(d['screens']):
            unit = directory/str(j)
            need(read(unit/'issued.spent')==g['requests'][j] and read(unit/'screen.json')==s and
                 sha((unit/'task.bddl').read_bytes())==task.generate(i,j)[0]['bddl'],'wrong initial check')
        for n,r in enumerate(d['arms']):
            unit = directory/g['keys'][n]
            need(read(unit/'issued.spent')==read(unit/'replay.spent')==r['key'] and
                 read(unit/'confirmed.json')==r and read(unit/'measured.json')==
                 {k:r[k] for k in ('motion','wall_ns','key')} and
                 sha((unit/'task.bddl').read_bytes())==task.generate(i,n%4)[0]['bddl'] and
                 sha((unit/'applied.bin').read_bytes())==r['motion']['commands'],'wrong raw record')
            need((unit/'applied.bin').stat().st_size == task.TICKS*7*4, 'incorrect action length')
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
    need(read(HERE/(order['phase']+'.release.json'))==order and base.is_dir() and not base.is_relative_to(ROOT) and
         not (HERE/(opt.phase+'.json.gz')).exists() and not (HERE/'tail.json.gz').exists(),'closed')
    root = base/('MOR-410-'+opt.phase+'-'+order['plan'][:12])
    (dispatch if opt.dispatch else publish)(root,order)
