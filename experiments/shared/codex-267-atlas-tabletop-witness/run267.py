"""CPU-only tabletop controls derived from 226, no renderer or policy. One primary and one independent replay per ticket."""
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

import plan267 as plan
from plan267 import HERE,bank,encode,cpu,need,p,read,save,sha,w,judge,previous,source,FIRST
from vla_diag_atlas_two_bin_score import metrics

PLAN = '3604bb6ae9c1124549ecc1cb07d41324017d12d3458f496c7764d286fc285c0c'


def job(i):
    need(type(i) is int and 0<=i<350 and plan.locked()[1]==PLAN,'unregistered control')
    return plan.locked()[0][i]


def ticket(i):
    return dict(index=i,key=job(i)['key'],roster=PLAN)


def inspect(i,row):
    need(set(row)=={'ticket','physical','replay'} and encode(row['ticket'])==encode(ticket(i)) and
         row['replay']==sha(encode(row['physical'])),'trial or independent replay drift')
    j = job(i)
    d = row['physical']
    need(set(d)=={'commands','states','events','streams','sim_us'} and type(d['sim_us']) is int and
         d['sim_us']==28_000_000 and all(type(d[k]) is str and re.fullmatch('[0-9a-f]{64}',d[k])
                                       for k in ('commands','states')), 'physical record drift')
    s = cpu.scene(j['slot'])
    need(s.id==j['scene'] and s.start(0)['start_id']==j['start'],'wrong tabletop scene')
    # Only the names are supplied to the legacy event counter, never to the environment.
    return judge.witness(plan.vocabulary(s),j['goal'],d['streams'],d['events'])


def handover(j,folder,existing):
    s = cpu.scene(j['slot'])
    path,seed = cpu.g.admission.task_file(s,0,j['goal'],folder,existing=existing)
    need(s.id==j['scene'] and sha(path.read_bytes())==j['bddl'] and seed==j['seed'],'different BDDL')
    env = cpu.g.engine(path,seed)
    try:
        snapshot = cpu.observe(env,s)
        original = source.physical()['rows'][j['slot']]['branches'][p.GOALS.index(j['goal'])]
        need(not cpu.check(s,snapshot) and encode(snapshot)==encode(original) and
             sha(encode(snapshot))==j['reset'] and snapshot['state']['trace']==j['trace'] and
             snapshot['state']['end']==j['end'] and
             env.env.parsed_problem['goal_state']==s.detail(j['goal'])['predicates'],'reset mismatch')
        return env,s
    except BaseException:
        env.close()
        raise


def episode(env,s,goal,tape):
    rec = previous.Recorder(env,s,goal)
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
        for path in w.commands(rec,s,goal):
            api = w.pc.Exam('two transfers',obs,step,budget=280,rgb=False)
            need(len(asyncio.run(w.pc.execute(api,path)))==14,'incomplete controller')
    else:
        need(tape.shape==(560,7) and tape.dtype==np.float32,'wrong replay')
        for u in tape:
            step(u)
    u = np.asarray(actions,dtype='<f4')
    need(len(rows)==560 and np.array_equal(u[:,-1],([-1]*80+[1]*140+[-1]*60)*2),'gripper schedule')
    full = metrics.clock_report(rec.clock.fields(),560,None)['full']
    need(full['complete_calls']==0 and abs(full['sim_s']-28.)<1e-6,'unexpected model or clock')
    other = metrics._collateral({bank.inst(bank.BYSTANDER)},rec.poses,rec.robot_touch,rec.fingers,560,set(rec.bodies))
    streams = dict(atoms={name:''.join(map(str,v)) for name,v in zip(judge.ATOMS,zip(*rows),strict=True)},
                   fingers={k:''.join(str(m.get(k,0)) for m in rec.fingers) for k in sorted(rec.bodies)},collateral=other)
    events = [w.event(rec,bank.inst(obj),i) for i,obj in enumerate((s.a,s.b))]
    result = dict(commands=sha(u.tobytes()),states=sha(encode(states)),events=events,streams=streams,
                  sim_us=round(full['sim_s']*1e6))
    judge.witness(plan.vocabulary(s),goal,streams,events)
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
        env,s = handover(j,folder,replay)
        tape = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        result,u = episode(env,s,j['goal'],tape)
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
         p.native()==read(cpu.HERE/'native.json'),'identity, parser or asset mismatch')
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
