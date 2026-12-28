"""A deterministic, privileged feasibility controller; no policy, camera or simulator state writes."""
from __future__ import annotations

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

import plan221 as plan
from plan221 import HERE,bank,encode,g,need,pack,r,read,save,sha,w
import vla_diag_atlas_pack_score as judge
from vla_diag_atlas_pack_score import metrics


def job(i):
    need(type(i) is int and 0<=i<82,'unknown packing slot')
    return plan.locked()[0][i]


def ticket(i):
    return dict(index=i,key=job(i)['key'],roster=plan.locked()[1])


def inspect(i,row):
    need(set(row)=={'ticket','physical','replay'} and encode(row['ticket'])==encode(ticket(i)) and
         row['replay']==sha(encode(row['physical'])),'unbound trial')
    d = row['physical']
    need(set(d)=={'commands','states','streams','events','sim_us','release_mm'} and
         all(type(d[k]) is str and re.fullmatch('[0-9a-f]{64}',d[k]) for k in ('commands','states')) and
         d['sim_us']==28_000_000 and len(d['release_mm'])==2 and
         all(type(x) is int and abs(x)<5000 for xy in d['release_mm'] for x in xy) and
         all(len(xy)==2 for xy in d['release_mm']),'corrupt physical receipt')
    span = np.linalg.norm(np.diff(d['release_mm'],axis=0))
    expected = 56*np.sqrt(2) if g.scene(job(i)['slot']).receiver=='basket' else 120
    need(abs(span-expected)<2,'wrong drop-point span')
    return judge.witness(job(i)['scene'],d['streams'],d['events'])


def destinations(s,centre,axes,half,first):
    # The long tray axis is local Z in this asset. Select in site coordinates before projection.
    need(axes.shape==(3,3) and np.isfinite(axes).all() and np.allclose(axes.T@axes,np.eye(3),atol=1e-6),
         'invalid site axes')
    if s.receiver=='basket':
        need(abs(axes[2,2])>.99,'unexpected basket orientation')
        delta = .028*(axes[:2,0]+axes[:2,1])
    else:
        axis = int(np.argmax(half))
        need(abs(axes[2,axis])<.01 and half[axis]>.12,'unexpected tray axis')
        delta = .060*axes[:2,axis]
    if float(np.dot(first-centre,delta))<=0:
        delta = -delta
    return [centre+delta,centre-delta]


def targets(rec,s):
    site = rec.m.site(bank.inst(s.receiver)+'_contain_region').id
    body = rec.native.robots[0].robot_model.eef_name
    current = rec.d.xquat[rec.m.body(body).id].copy()
    shapes = []
    for obj in (s.a,s.b):
        points,_ = w.geo.boxes(rec.m,rec.d,rec.bodies[bank.inst(obj)])
        shapes.append(w.geo.bounds(points))
    xy = destinations(s,rec.d.site_xpos[site,:2].copy(),rec.d.site_xmat[site].reshape(3,3),
                      rec.m.site_size[site],shapes[0][0][:2])
    paths = []
    for obj,shape,dst in zip((s.a,s.b),shapes,xy,strict=True):
        path = w.path(obj,*shape,dst,s.receiver,current)
        paths.append(path)
        current = path[-1][3:7]
    return paths,[[round(float(x)*1000) for x in pt] for pt in xy]


def handover(j,folder,existing):
    s = pack.scene(j['scene'])
    m,source = plan.compile_job(j['slot'])
    path = folder/'episode.bddl'
    if not existing:
        with path.open('xb') as f:
            f.write(source.encode())
    need(sha(path.read_bytes())==j['bddl']==m['bddl_sha256'] and m['seed']==j['seed'],'changed BDDL')
    env = r.engine(path,j['seed'])
    try:
        state = r.observe(env,s,j['seed'])
        need(r.passed(state) and state['trace']==j['trace'] and state['end']==j['end'] and
             abs(float(env.env.workspace_offset[2])-g.WORLD[s.arena][2])<1e-6 and
             env.env.parsed_problem['goal_state']==m['predicates'],'handover mismatch')
        return env,s
    except BaseException:
        env.close()
        raise


def episode(env,s,tape):
    # Only the five body names are borrowed for monitor construction. The old
    # single-target finish() is never called. Both actual predicates are monitored from tick one.
    rec = w.pc.TransferRecorder(env,r.signature(s).id,'ar',w.STEPS)
    rec.scene_id,rec.goal,rec.atoms = s.id,pack.GOAL,s.detail(pack.GOAL)['predicates']
    paths,where = targets(rec,s)
    actions,states,rows = [],[],[]
    obs = env.env._get_observations()
    def step(u):
        nonlocal obs
        need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and np.max(abs(u))<=1,'command')
        actions.append(u.copy())
        obs,_,_,_ = env.env.step(u.copy())
        w.pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(u[-1])
        code = w.pc.atom_codes(env,rec,s)
        need(rec.satisfied[-1]==bool(code[1]&code[3]&1)==bool(env.env._check_success()),'native joint predicate drift')
        rows.append(code)
        return obs
    if tape is None:
        for path in paths:
            api = w.pc.Exam('pack two objects',obs,step,budget=280,rgb=False)
            need(len(asyncio.run(w.pc.execute(api,path)))==14,'incomplete controller')
    else:
        need(tape.shape==(560,7) and tape.dtype==np.float32,'wrong replay')
        for u in tape:
            step(u)
    u = np.asarray(actions,dtype='<f4')
    need(tuple(w.pc.ATOMS)==judge.ATOMS and len(rows)==560 and
         np.array_equal(u[:,-1],([-1]*80+[1]*140+[-1]*60)*2),'changed grip or action schedule')
    full = metrics.clock_report(rec.clock.fields(),560,None)['full']
    need(full['complete_calls']==0 and abs(full['sim_s']-28.)<1e-6,'unexpected call or clock')
    names = set(rec.bodies)
    bystanders = {bank.inst('plate'),bank.inst(bank.BYSTANDER)}
    other = metrics._collateral(bystanders,rec.poses,rec.robot_touch,rec.fingers,560,names)
    streams = dict(atoms={name:''.join(map(str,v)) for name,v in zip(judge.ATOMS,zip(*rows),strict=True)},
                   fingers={k:''.join(str(m.get(k,0)) for m in rec.fingers) for k in sorted(names)},collateral=other)
    events = [w.event(rec,bank.inst(obj),i) for i,obj in enumerate((s.a,s.b))]
    physical = dict(commands=sha(u.tobytes()),states=sha(encode(states)),events=events,streams=streams,
                    sim_us=round(full['sim_s']*1e6),release_mm=where)
    judge.witness(s.id,streams,events)
    return physical,u


def execute(payload):
    root,i,replay = payload
    j = job(i)
    folder = root/j['key']
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    if replay:
        need(read(folder/'ticket.json')==ticket(i),'different parent')
        save(folder/'replay.lock',ticket(i))
    else:
        folder.mkdir()
        save(folder/'ticket.json',ticket(i))
    env = None
    try:
        env,s = handover(j,folder,replay)
        tape = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        result,u = episode(env,s,tape)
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


def run(root,workers,pilot_pin):
    pilot = pilot_pin is None
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 1<=workers<=12,'CPU gate')
    need(plan.native()==read(HERE/'native.json'),'BDDL validation drift')
    if pilot:
        need(not (HERE/'pilot.json').exists(),'closed pilot')
        root.mkdir()
    else:
        need(not (HERE/'rest.json.gz').exists(),'closed remainder')
        prev = read(root/'pilot.json')
        need(len(prev)==4 and sha(encode(prev))==pilot_pin,'wrong pilot')
        for i,row in enumerate(prev):
            inspect(i,row)
            need(read(root/job(i)['key']/'receipt.json')==row,'individual pilot drift')
    session = root/('first' if pilot else 'remaining')
    session.mkdir()
    need(r.configure(session)==r.prior()['stack'] and g.p.verify_assets()==read(g.HERE/'plan.json')['assets'],'runtime drift')
    w.geo.jaw.verify_robot()
    ids = list(range(4) if pilot else range(4,82))
    need(not any((root/job(i)['key']).exists() for i in ids),'unresolved attempt')
    save(session/'roster.json',[ticket(i) for i in ids])
    for replay in (False,True):
        results = []
        # Never replay in the process that generated the actions.
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
            for i,result in zip(ids,pool.map(execute,[(root,i,replay) for i in ids]),strict=True):
                results.append(result)
                print('REPLAY' if replay else 'PRIMARY',i,flush=True)
        if not replay:
            need(results==[job(i)['key'] for i in ids],'wrong control order')
    for i,row in zip(ids,results,strict=True):
        inspect(i,row)
    save(root/('pilot.json' if pilot else 'rest.json'),results)
    print('SEALED',len(results),sha(encode(results)),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--workers',type=int,default=4)
    ap.add_argument('--pilot-pin')
    args = ap.parse_args()
    run(args.root.resolve(),args.workers,args.pilot_pin)
