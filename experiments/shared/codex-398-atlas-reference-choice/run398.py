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
import read398 as audit
from read398 import (ARMS, HERE, PHASES, ROOT, check_spec, encode, group, lock, need, BASE, permit, pin,
                     read, save, sha, task)
import run367 as sim
from types import SimpleNamespace


def initialize(root,seal):
    need(lock() == seal, 'worker source drift')
    os.environ.update(sim.platform.environment(root))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    sim.initialize(root,BASE)


@contextmanager
def scene(folder,i,role,approved=None,replay=False):
    from run213 import engine,Monitor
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
        m = Monitor(env,job)
        raw,start = m.reset()
        delta = m.origin[2,:2]-m.origin[:2,:2]
        start.update(gaps_um=[round(float(v)*1e6) for v in delta[:,0]],
                     sides_um=[round(float(v)*1e6) for v in delta[:,1]],end=m.state())
        need(approved is None or encode(approved)==encode(start),'unmatched reset')
        yield m,job['instruction'],start,raw
    finally:
        env.close()


def commands(m, reference, arm):
    # Reindex only the commissioning controller, never the monitor, state or evidence.
    # The 367 controller moves index 0 toward index 1 using their measured depth gap.
    if arm == 'idle':
        return sim.commands(m, 'idle')
    view = SimpleNamespace(origin=m.origin[[2, reference]], env=m.env, box=lambda j: m.box(2))
    return sim.commands(view, 'move-a')


def record(folder,i,role,arm,start,replay):
    import numpy as np
    if arm is None:
        need(not replay and read(folder/'issued.spent')==group(i)['requests'][role],'screen not authorized')
        with scene(folder,i,role) as (m,_,measured,_):
            return sim.pictures(m,measured)
    key = group(i)['keys'][ARMS.index(arm)]
    need(folder.name==read(folder/'issued.spent')==key and role==int(arm=='toward-1'),'wrong control')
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
    for j in (0,1):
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
            role = int(n==1)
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
        need({p.name for p in directory.iterdir()}=={'0','1','closed.json',*(r['key'] for r in d['arms'])},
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
                 sha((unit/'task.bddl').read_bytes())==task.generate(i,int(n==1))[0]['bddl'] and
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
    root = base/('MOR-398-'+opt.phase+'-'+order['plan'][:12])
    (dispatch if opt.dispatch else publish)(root,order)
