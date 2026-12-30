"""CPU-only handover and a single sensor read. Keep all raw bytes private."""
import os
os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
from pathlib import Path
from time import perf_counter_ns as clock
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan297 as p
from plan297 import need, sha, pin, write, read
import numpy as np
import native_reset as reset
import sightlines as rays


def sensor(env,scene):
    """Distance of the first visible surface. Body IDs only reach the evaluator."""
    import mujoco as mj
    m,d = env.sim.model._model,env.sim.data._data
    c = m.camera('agentview').id
    need(not m.cam_orthographic[c] and not np.any(m.cam_sensorsize[c]) and rays.SIDE==96,'camera profile')
    start = clock()
    view = rays.directions(m.cam_fovy[c],d.cam_xmat[c])
    geom = np.empty(len(view),dtype=np.int32)
    distance = np.empty(len(view))
    groups = mj.MjvOption().geomgroup.copy()
    groups[0],groups[1] = 0,1
    mj.mj_multiRay(m,d,d.cam_xpos[c],view.ravel(),groups,1,-1,geom,distance,len(view),1e6)
    valid = geom>=0
    need(np.array_equal(valid,distance>=0) and np.isfinite(distance).all(),'bad samples')
    raw = np.where(valid,distance,0).astype('<f4').tobytes()
    elapsed = clock()-start
    roots = [env.env.obj_body_id[p.bank.inst(o)] for o in scene.objects]
    owner = np.full(m.nbody,-1,dtype=int)
    for b in range(1,m.nbody):
        owner[b] = roots.index(b) if b in roots else owner[m.body_parentid[b]]
    hits = owner[m.geom_bodyid[geom[valid]]]
    counts = dict(zip(scene.objects,np.bincount(hits[hits>=0],minlength=len(roots)).tolist(),strict=True))
    return raw,counts,elapsed


def handover(job,folder,expect=None):
    s = p.scene(job)
    text = s.compile(job['layout'],'ap-br')[1].encode()
    need(sha(text)==job['host'],'host mismatch')
    path = folder/'task.bddl'
    with path.open('xb') as f:
        f.write(text)
    env = reset.engine(path,job['seed'])
    try:
        detail = reset.observe(env,s,job['seed'])
        write(folder/'settle.json',detail)
        need(reset.passed(detail),'unstable or initially satisfied')
        before = env.sim.data._data.time
        raw,hits,latency = sensor(env,s)
        end = sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
        need(detail['end']==end and before==env.sim.data._data.time,'sensor changed state or clock')
        y = [env.sim.data._data.xpos[env.env.obj_body_id[p.bank.inst(n)],1]-env.env.workspace_offset[1]
             for n in p.pair(job)]
        need(min(y)<-.05 and max(y)>.05,'not one per side')
        sides = {n:p.SIDES[int(v>0)] for n,v in zip(p.pair(job),y,strict=True)}
        row = dict(key=job['key'],end=end,trace=detail['trace'],settle=pin(detail),sensor=sha(raw),
                   hits=hits,sides=sides,reads=1,advanced_us=0)
        write(folder/'view.json',row)
        write(folder/'timing.json',dict(read_ns=latency))
        check(job,row)
        if expect is None:
            with (folder/'depth.f32').open('xb') as f:
                f.write(raw)
        else:
            need(row==expect,'unmatched handover')
        return env,row
    except BaseException:
        env.close()
        raise


def check(job,row):
    names = p.pair(job)
    need(set(row)=={'key','end','trace','settle','sensor','hits','sides','reads','advanced_us'}
         and row['key']==job['key'] and row['reads']==1 and row['advanced_us']==0,'bad binding')
    for k in ('sensor','settle','end','trace'):
        need(len(bytes.fromhex(row[k]))==32 and len(set(row[k]))>1,'digest')
    need(set(row['sides'])==set(names) and set(row['sides'].values())==set(p.SIDES),'missing side')
    need(all(row['sides'][n]==p.SIDES[(i+job['layout'])%2] for i,n in enumerate(names)),'crossed placement')
    hits = row['hits']
    need(set(hits)==set(p.scene(job).objects) and all(type(n) is int and n>=0 for n in hits.values())
         and sum(hits.values())<=96**2 and min(hits[n] for n in names)>=12,'not jointly visible')


def one(args):
    root,job = args
    folder = root/job['key']
    folder.mkdir()
    write(folder/'issued.json',job)
    env,row = handover(job,folder)
    env.close()
    return row


def check_set(jobs,rows):
    for j,r in zip(jobs,rows,strict=True):
        check(j,r)
    for k in ('key','end','trace','sensor'):
        need(len({r[k] for r in rows})==len(rows),'repeated '+k)


def collect(root,name):
    jobs = p.subset(name)
    out = []
    for j in jobs:
        folder = root/j['key']
        r = read(folder/'view.json')
        detail = read(folder/'settle.json')
        raw = (folder/'depth.f32').read_bytes()
        need(read(folder/'issued.json')==j and len(raw)==96*96*4 and sha(raw)==r['sensor'] and reset.passed(detail)
             and pin(detail)==r['settle'] and all(detail[k]==r[k] for k in ('end','trace')),'sensor ledger')
        out.append(r)
    check_set(jobs,out)
    return out


def capture(root,name,order,workers):
    jobs = p.subset(name)
    need(pin(jobs)==order and 1<=workers<=4,'order or worker count')
    if name=='pilot':
        root.mkdir(parents=True)
    prior = {'pilot':0,'train_rest':1,'test_pilot':16,'test_rest':17}[name]
    previous = p.roster()[:prior]
    need({f.name for f in root.iterdir() if f.is_dir() and len(f.name)==64}=={j['key'] for j in previous},
         'unfinished or duplicate issue')
    prev = [read(root/j['key']/'view.json') for j in previous]
    check_set(previous,prev)
    phase = root/name
    phase.mkdir()
    need(reset.configure(phase)==p.STACK,'unapproved simulator')
    write(phase/'order.json',jobs)
    with ProcessPoolExecutor(max_workers=min(workers,len(jobs)),mp_context=mp.get_context('spawn')) as pool:
        for i,r in enumerate(pool.map(one,[(root,j) for j in jobs]),1):
            print('SENSOR',i,pin(r),flush=True)
    rows = collect(root,name)
    check_set(previous+jobs,prev+rows)
    write(phase/'complete.json',rows)
    print('SEALED',name,pin(rows),'cumulative',pin(prev+rows))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('phase',choices=['pilot','train_rest','test_pilot','test_rest'])
    ap.add_argument('--order',required=True)
    ap.add_argument('--workers',type=int,choices=range(1,5),default=2)
    args = ap.parse_args()
    capture(args.root.resolve(),args.phase,args.order,args.workers)
