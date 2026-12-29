"""One geometry witness and independent CPU replay per new shared-bin task. No policy or renderer."""
import argparse
import asyncio
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing
import os
from pathlib import Path
import re
import traceback

import numpy as np

import plan270 as plan
from plan270 import HERE, FIRST, bank, cpu, encode, judge, need, p, previous, read, save, sha, source, square, w
from judge270 import witness

PLAN = 'df2735ae2346206c99ad357a62624bbc71f49d59bd9f9fdd2964102d5c9ab1ba'


def job(i):
    need(type(i) is int and 0<=i<350 and plan.locked()[1]==PLAN, 'unregistered trial')
    return plan.locked()[0][i]


def ticket(i):
    return dict(index=i,key=job(i)['key'],roster=PLAN)


def inspect(i,row):
    need(set(row)=={'ticket','physical','replay'} and encode(row['ticket'])==encode(ticket(i)) and
         row['replay']==sha(encode(row['physical'])), 'unbound trial')
    d = row['physical']
    need(set(d)=={'commands','states','events','streams','sim_us','release_mm','reset'} and
         type(d['sim_us']) is int and d['sim_us']==28_000_000 and d['reset']==job(i)['reset'] and
         all(type(d[k]) is str and re.fullmatch('[0-9a-f]{64}',d[k]) for k in ('commands','states')),
         'incompatible physical record')
    pts = d['release_mm']
    need(len(pts)==2 and all(len(pt)==2 and all(type(v) is int and abs(v)<5000 for v in pt) for pt in pts),
         'invalid drop points')
    span = 120 if job(i)['goal']=='ap-bp' else 56*np.sqrt(2)
    need(abs(float(np.linalg.norm(np.diff(pts,axis=0)))-span)<2, 'wrong separation')
    return witness(job(i),d['streams'],d['events'])


def destinations(receiver,centre,axes,half,first):
    # Same site-frame rule as 221: never adapt to observed outcomes.
    need(axes.shape==(3,3) and np.isfinite(axes).all() and np.allclose(axes.T@axes,np.eye(3),atol=1e-6),
         'invalid site axes')
    if receiver=='basket':
        need(abs(axes[2,2])>.99,'unexpected basket orientation')
        delta = .028*(axes[:2,0]+axes[:2,1])
    else:
        axis = int(np.argmax(half))
        need(receiver=='wooden_tray' and abs(axes[2,axis])<.01 and half[axis]>.12,'unexpected tray axis')
        delta = .060*axes[:2,axis]
    if float(np.dot(first-centre,delta))<=0:
        delta = -delta
    return [centre+delta,centre-delta]


def targets(rec,s,goal):
    receiver = s.assignments(goal)[0][1]
    site = rec.m.site(bank.inst(receiver)+'_contain_region').id
    body = rec.native.robots[0].robot_model.eef_name
    current = rec.d.xquat[rec.m.body(body).id].copy()
    shapes = []
    for obj in (s.a,s.b):
        points,_ = w.geo.boxes(rec.m,rec.d,rec.bodies[bank.inst(obj)])
        shapes.append(w.geo.bounds(points))
    xy = destinations(receiver,rec.d.site_xpos[site,:2].copy(),rec.d.site_xmat[site].reshape(3,3),
                      rec.m.site_size[site],shapes[0][0][:2])
    paths = []
    for obj,shape,dst in zip((s.a,s.b),shapes,xy,strict=True):
        path = w.path(obj,*shape,dst,receiver,current)
        paths.append(path)
        current = path[-1][3:7]
    return paths,[[round(float(x)*1000) for x in pt] for pt in xy]


def handover(j,folder,replay):
    s = square.SCENES[j['scene']]
    m,text = s.compile(0,j['goal'])
    path = folder/'episode.bddl'
    if not replay:
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha(path.read_bytes())==j['bddl']==m['bddl_sha256'] and m['seed']==j['seed'],'changed BDDL')
    env = cpu.g.engine(path,j['seed'])
    try:
        snapshot = cpu.observe(env,s)
        reference = source.physical()['rows'][j['slot']]['branches'][0]
        need(not cpu.check(s,snapshot) and encode(snapshot)==encode(reference) and
             sha(encode(snapshot))==j['reset'] and snapshot['state']['trace']==j['trace'] and
             snapshot['state']['end']==j['end'] and env.env.parsed_problem['goal_state']==m['predicates'],
             'changed reset or goal')
        return env,s,sha(encode(snapshot))
    except BaseException:
        env.close()
        raise


def episode(env,s,j,reset,tape):
    goal = j['goal']
    rec = previous.Recorder(env,s,goal)
    paths,points = targets(rec,s,goal)
    actions,states,rows = [],[],[]
    obs = env.env._get_observations()
    columns = [judge.ATOMS.index(k) for k in goal.split('-')]
    def step(u):
        nonlocal obs
        need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and np.max(abs(u))<=1,'command')
        actions.append(u.copy())
        obs,_,_,_ = env.env.step(u.copy())
        w.pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(u[-1])
        code = w.pc.atom_codes(env,rec,s)
        need(rec.satisfied[-1]==all(code[k]&1 for k in columns)==bool(env.env._check_success()),
             'native and monitored goals disagree')
        rows.append(code)
        return obs
    if tape is None:
        for path in paths:
            api = w.pc.Exam('two transfers',obs,step,budget=280,rgb=False)
            need(len(asyncio.run(w.pc.execute(api,path)))==14,'incomplete controller')
    else:
        need(tape.shape==(560,7) and tape.dtype==np.float32,'wrong replay')
        for u in tape:
            step(u)
    u = np.asarray(actions,dtype='<f4')
    need(len(rows)==560 and np.array_equal(u[:,-1],([-1]*80+[1]*140+[-1]*60)*2),'gripper schedule')
    full = judge.metrics.clock_report(rec.clock.fields(),560,None)['full']
    need(full['complete_calls']==0 and abs(full['sim_s']-28.)<1e-6,'unexpected model or clock')
    bystanders = set(rec.bodies)-{bank.inst(obj) for pair in s.assignments(goal) for obj in pair}
    other = judge.metrics._collateral(bystanders,rec.poses,rec.robot_touch,rec.fingers,560,set(rec.bodies))
    robot = {obj:''.join('1' if obj in t else '0' for t in rec.robot_touch) for obj in sorted(bystanders)}
    streams = dict(robot=robot,atoms={name:''.join(map(str,v)) for name,v in zip(judge.ATOMS,zip(*rows),strict=True)},
                   fingers={k:''.join(str(m.get(k,0)) for m in rec.fingers) for k in sorted(rec.bodies)},collateral=other)
    events = [w.event(rec,bank.inst(obj),i) for i,obj in enumerate((s.a,s.b))]
    result = dict(reset=reset,release_mm=points,commands=sha(u.tobytes()),states=sha(encode(states)),events=events,streams=streams,
                  sim_us=round(full['sim_s']*1e6))
    witness(j,streams,events)
    return result,u


def execute(payload):
    root,i,replay = payload
    j = job(i)
    folder = root/j['key']
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    config = root/('first' if i<FIRST else 'remaining')/'config'
    need(os.environ.get('LIBERO_CONFIG_PATH')==str(config) and (config/'config.yaml').is_file(),
         'missing isolated runtime')
    if replay:
        need(read(folder/'ticket.json')==ticket(i),'different parent')
        save(folder/'replay.lock',ticket(i))
    else:
        folder.mkdir()
        save(folder/'ticket.json',ticket(i))
    env = None
    try:
        env,s,reset = handover(j,folder,replay)
        tape = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        result,u = episode(env,s,j,reset,tape)
        if not replay:
            with (folder/'actions.npy').open('xb') as stream:
                np.save(stream,u,allow_pickle=False)
            save(folder/'primary.json',result)
            return j['key']
        need(tape.dtype==np.float32 and u.tobytes()==tape.tobytes() and
             encode(result)==encode(read(folder/'primary.json')),'physical trace mismatch')
        row = dict(ticket=ticket(i),physical=result,replay=sha(encode(result)))
        inspect(i,row)
        save(folder/'receipt.json',row)
        return row
    except BaseException:
        (folder/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def verify_receipt(root,i,row):
    folder = root/job(i)['key']
    flags = inspect(i,row)
    need(encode(ticket(i))==encode(read(folder/'ticket.json'))==encode(read(folder/'replay.lock')) and
         encode(row)==encode(read(folder/'receipt.json')) and
         encode(row['physical'])==encode(read(folder/'primary.json')),'different individual receipt')
    return flags


def run(root,workers,pilot_pin):
    pilot = pilot_pin is None
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and type(workers) is int and 1<=workers<=4,'CPU gate')
    need(plan.locked()[1]==PLAN and p.old.verify_assets()==p.locked()[0]['assets'] and
         plan.native()==read(HERE/'native.json'),'identity, parser or asset mismatch')
    if pilot:
        need(not (HERE/'pilot.json').exists(),'closed pilot')
        root.mkdir()
    else:
        need(not (HERE/'rest.json.gz').exists(),'closed remainder')
        prev = read(root/'pilot.json')
        need(len(prev)==FIRST and sha(encode(prev))==pilot_pin==read(root/'first/complete.json'),'different pilot')
        for i,row in enumerate(prev):
            verify_receipt(root,i,row)
    session = root/('first' if pilot else 'remaining')
    session.mkdir()
    need(cpu.g.configure(session)==cpu.g.prior()['stack'],'runtime drift')
    w.geo.jaw.verify_robot()
    ids = list(range(FIRST) if pilot else range(FIRST,len(plan.locked()[0])))
    need(not any((root/job(i)['key']).exists() for i in ids),'unresolved attempt')
    save(session/'roster.json',[ticket(i) for i in ids])
    for replay in (False,True):
        results = []
        # Fresh interpreter pool for replay. Do not execute the controller to regenerate actions.
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
            for offset in range(0,len(ids),workers):
                batch = ids[offset:offset+workers]
                for i,result in zip(batch,pool.map(execute,[(root,i,replay) for i in batch]),strict=True):
                    results.append(result)
                    print('REPLAY' if replay else 'PRIMARY',i,flush=True)
        if not replay:
            need(results==[job(i)['key'] for i in ids],'wrong control order')
    for i,row in zip(ids,results,strict=True):
        verify_receipt(root,i,row)
    save(root/('pilot.json' if pilot else 'rest.json'),results)
    stamp = sha(encode(results))
    save(session/'complete.json',stamp)
    print('SEALED',len(results),stamp,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--workers',type=int,default=4)
    ap.add_argument('--pilot-pin')
    args = ap.parse_args()
    run(args.root.resolve(),args.workers,args.pilot_pin)
