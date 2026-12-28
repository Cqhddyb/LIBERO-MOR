"""CPU-only, privileged two-bin feasibility. One primary and one independent replay per ticket."""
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

import plan226 as plan
from plan226 import HERE,bank,encode,gate,need,r,read,save,sha,w,judge
from vla_diag_atlas_two_bin_score import metrics

PLAN = '7fb64b1f351b12a13191c3d42066dfbe879042426e31251579ca313a244915cc'


def job(i):
    need(type(i) is int and 0<=i<120 and plan.locked()[1]==PLAN,'unregistered control')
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
    return judge.witness(j['scene'],j['goal'],d['streams'],d['events'])


class Recorder(metrics.TransferRecorder):
    """Use the original observation logic but build ownership from the actual generated scene."""
    def __init__(self,env,s,goal):
        from auditable_verifier import FourSuiteFingerMonitor
        self.scene_id,self.goal,self.horizon = s.id,goal,w.STEPS
        self.atoms = s.detail(goal)['predicates']
        self.native = native = env.env
        self.monitor = FourSuiteFingerMonitor(env)
        self.m,self.d = self.monitor.m,self.monitor.d
        names = set(map(bank.inst,s.objects))
        need(len(native.robots)==1 and names==set(native.objects_dict)==set(self.monitor.body_to_instance.values()),
             'incomplete monitor')
        self.bodies = {obj:native.obj_body_id[obj] for obj in sorted(names)}
        root = self.m.body(native.robots[0].robot_model.root_body).id
        self.robot = {root}
        for b in range(1,self.m.nbody):
            if int(self.m.body_parentid[b]) in self.robot:
                self.robot.add(b)
        need(root>0 and self.monitor.finger_geoms and all(int(self.m.geom_bodyid[g]) in self.robot
             for g in self.monitor.finger_geoms),'robot contact tree')
        self.poses = {obj:[] for obj in self.bodies}
        self.robot_touch,self.fingers,self.satisfied,self.gripper = [],[],[],[]
        self.clock = metrics.EpisodeClock()
        self._poses()
        self.clock.mark(self.d.time)

    def finish(self):
        raise RuntimeError('use the two-bin scorer, not the original plate registry')


def handover(j,folder,existing):
    s = gate.scene(j['slot'])
    path,seed = gate.g.admission.task_file(s,0,j['goal'],folder,existing=existing)
    need(s.id==j['scene'] and sha(path.read_bytes())==j['bddl'] and seed==j['seed'],'different BDDL')
    env = r.engine(path,seed)
    try:
        state = r.observe(env,s,seed)
        need(r.passed(state) and state['trace']==j['trace'] and state['end']==j['end'] and
             abs(float(env.env.workspace_offset[2])-gate.g.WORLD[s.arena][2])<1e-6 and
             env.env.parsed_problem['goal_state']==s.detail(j['goal'])['predicates'],'reset mismatch')
        return env,s
    except BaseException:
        env.close()
        raise


def episode(env,s,goal,tape):
    rec = Recorder(env,s,goal)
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
    judge.witness(s.id,goal,streams,events)
    return result,u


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


def run(root,workers,pilot_pin):
    pilot = pilot_pin is None
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 1<=workers<=12,'CPU gate')
    need(gate.p.native()==read(gate.HERE/'native.json'),'BDDL validation drift')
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
    need(r.configure(session)==r.prior()['stack'] and gate.p.old.verify_assets()==read(gate.HERE/'plan.json')['assets'],'runtime drift')
    w.geo.jaw.verify_robot()
    ids = list(range(4) if pilot else range(4,120))
    need(not any((root/job(i)['key']).exists() for i in ids),'unresolved attempt')
    save(session/'roster.json',[ticket(i) for i in ids])
    for replay in (False,True):
        results = []
        # Never replay in the process that generated the actions.
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
            for offset in range(0,len(ids),workers):
                batch = ids[offset:offset+workers]
                for i,result in zip(batch,pool.map(execute,[(root,i,replay) for i in batch]),strict=True):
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
