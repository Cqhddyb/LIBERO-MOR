"""AT02e. Robot-executed witnesses for two placements, not policy observations or scores."""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import gc
import json
import math
import multiprocessing
import os
from pathlib import Path
import re
import traceback

import numpy as np

from bank_audit import bank, encode, need, sha
from native_reset import BRANCHES, configure, save
import pose_controls as pc
import witness_geometry as geo

STEPS = 2*pc.N
RULE = 'atlas-dual-pick-geometry-v1'
RIMS = {'akita_black_bowl','red_coffee_mug','porcelain_mug'}


def identity(job, goal):
    meta = bank.SCENES[job['scene']].compile(job['init'],goal)[0]
    return sha(encode([RULE,pc.VERSION,meta['request_id'],job['trace'],job['end'],STEPS]))


def schedule():
    stack, jobs = geo.roster()
    planned = [(job,goal) for job in jobs if geo.pilot(job) for goal in BRANCHES]
    need(len({identity(*pair) for pair in planned}) == 40, 'pilot collision')
    return stack, planned


def wrist(close_x, current):
    # Local Y slides. A half-turn about horizontal angle a maps Y to (sin(2a), -cos(2a), 0).
    angle = math.pi/4 if close_x else math.pi/2
    choices = [[0.,math.cos(a),math.sin(a),0.] for a in (angle,angle+math.pi/2)]
    return max(choices,key=lambda q:abs(np.dot(q,current)))


def path(item, centre, dims, destination, receiver, current):
    floor = centre[2]-.5*dims[2]
    height = dims[2]
    need(.01 < height < .16 and .01 < min(dims[:2]) < .13, 'unsupported geometry')
    offset = np.zeros(2)
    if item in RIMS:
        # One pad inside, one outside. Avoid the handle, which lies on the Y side.
        offset[0] = -.5*dims[0]+.008
        pick = height-(.020 if item=='akita_black_bowl' else .026)
        close_x = True
    else:
        close_x = bool(dims[0]+.005 < dims[1])
        pick = .0125 if height < .04 else height-.027
    rot = wrist(close_x,current)
    src = centre[:2]+offset
    dst = destination+offset
    hi = .204+pick
    drop = pick+{'plate':.034,'basket':.153,'wooden_tray':.095}[receiver]
    def at(xy,z,opening):
        return [*xy.tolist(),float(z+floor),*rot,opening]
    return ([at(src,h,o) for h,o in ((hi,1),(hi,1),(height+.044,1),(pick,1),(pick,0),(pick+.082,0),(hi,0))]
            + [at(src+(dst-src)*u,hi,0) for u in (1/3,2/3,1.)]
            + [at(dst,h,o) for h,o in ((drop,0),(drop,1),(hi,1),(hi,1))])


def commands(rec, scene, goal):
    robot = rec.native.robots[0]
    current = rec.d.xquat[rec.m.body(robot.robot_model.eef_name).id].copy()
    plans = []
    for item, receiver in scene.assignments(goal):
        points,_ = geo.boxes(rec.m,rec.d,rec.bodies[bank.inst(item)])
        centre,dims = geo.bounds(points)
        if receiver == 'plate':
            dst = rec.d.xpos[rec.bodies[bank.inst(receiver)],:2]
        else:
            site = rec.m.site(bank.inst(receiver)+'_contain_region').id
            dst = rec.d.site_xpos[site,:2]
        plan = path(item,centre,dims,dst,receiver,current)
        plans.append(plan)
        current = plan[-1][3:7]
    return plans


def event(rec, name, index):
    start, stop = pc.N*index, pc.N*(index+1)
    masks = rec.fingers[start:stop]
    points = [p[:3] for p in rec.poses[name][start:stop+1]]
    motion = pc.motion(points,masks,name)
    grip = next((t for t in range(3,pc.N+1) if all(m.get(name)==3 for m in masks[t-3:t])),None)
    return [grip,motion['lifted'],motion['carried']]


def episode(env, scene, goal, replay=None):
    rec = pc.TransferRecorder(env,scene.id,goal,STEPS)
    states, actions, last = [], [], []
    raw = env.env._get_observations()
    def step(cmd):
        nonlocal raw
        need(cmd.shape==(7,) and cmd.dtype==np.float32 and np.isfinite(cmd).all() and np.max(abs(cmd))<=1.,'action')
        actions.append(cmd.copy())
        raw,_,_,_ = env.env.step(cmd.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(cmd[-1])
        if len(actions)>STEPS-10:
            last.append(pc.atom_codes(env,rec,scene))
        return raw
    if replay is None:
        # Bridge budgets are per primitive. Both share one uninterrupted simulation, contact monitor and clock.
        for plan in commands(rec,scene,goal):
            api = pc.Exam('two transfers',raw,step,budget=pc.N,rgb=False)
            need(len(asyncio.run(pc.execute(api,plan)))==14,'controller receipts')
    else:
        need(replay.shape==(STEPS,7),'wrong replay length')
        for u in replay:
            step(u)
    proc = rec.finish()
    full = proc.pop('clock')['full']
    need(abs(full['sim_s']-28.)<1e-6 and full['complete_calls']==0,'clock')
    u = np.asarray(actions,dtype='<f4')
    need(u.shape==(STEPS,7) and np.array_equal(u[:,-1],([-1]*80+[1]*140+[-1]*60)*2),'gripper schedule')
    t = proc['terminal']
    endpoint = pc.terminal_readout(last,None)
    need(t['goal_maintained']==all(endpoint['predicates'][g] for g in goal.split('-')),'predicate mismatch')
    result = dict(commands=sha(u.tobytes()), states=sha(encode(states)), process=sha(encode(proc)),
                  events=[event(rec,bank.inst(obj),i) for i,obj in enumerate((scene.a,scene.b))],
                  window=endpoint['window'], contact=bool(t['terminal_contact_steps']), strict=t['strict'],
                  strict20=t['strict20'], tolerant=proc['quality']['tolerant'], other_run3=t['other_run3'])
    return result,u


def score(goal, result):
    need(goal in BRANCHES and set(result)=={'commands','states','process','events','window','contact','strict',
                                            'strict20','tolerant','other_run3'},'witness fields')
    for name in ('commands','states','process'):
        need(re.fullmatch('[0-9a-f]{64}',result[name]),'unknown digest')
    for k in ('contact','strict','tolerant','other_run3'):
        need(type(result[k]) is bool,'invalid flag')
    need(result['strict20'] is None or type(result['strict20']) is bool, 'invalid follow-up')
    need(len(result['events'])==2,'missing transfer')
    for vector in result['events']:
        need(len(vector)==3, 'incomplete phase observation')
        previous = 3
        for v in vector:
            need(v is None or (type(v) is int and previous<=v<=pc.N),'invalid event order')
            previous = pc.N+1 if v is None else v
    window = result['window']
    need(len(window)==4 and all(re.fullmatch('[0123]{10}',w) for w in window),'invalid endpoint')
    enabled = set(goal.split('-'))
    cols = dict(zip(pc.ATOMS,window,strict=True))
    matches = {k:all(v in '13' for v in w) for k,w in cols.items()}
    correct = all(matches[k] for k in enabled)
    supported = all(cols[k]=='3'*10 for k in enabled)
    wrong = any(v in '13' for k in set(cols)-enabled for v in cols[k])
    need((correct and not result['contact']) == result['strict'] and (not result['tolerant'] or correct),
         'strict/window contradiction')
    carried = all(v[2] is not None for v in result['events'])
    return dict(n=1,strict=int(result['strict']),tolerant=int(result['tolerant']),other_run3=int(result['other_run3']),
                both_gripped=int(all(v[0] is not None for v in result['events'])),both_carried=int(carried),
                both_lifted=int(all(v[1] is not None for v in result['events'])),
                strict20=int(result['strict20'] is True),followed=int(result['strict20'] is not None),
                both_supported=int(supported),wrong=int(wrong),
                witnessed=int(carried and supported and result['strict'] and not wrong))


def one(payload):
    root,job,goal,replay = payload
    key = identity(job,goal)
    scene = bank.SCENES[job['scene']]
    folder = root/key
    if replay:
        need(not (folder/'receipt.json').exists(),'duplicate playback')
        save(folder/'replay.lock',key)
    else:
        folder.mkdir()
        save(folder/'lock.json',dict(key=key,**job,goal=goal))
    env = None
    try:
        env = geo.open_scene(job,folder,goal)
        actions = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        data, u = episode(env,scene,goal,actions)
        score(goal,data)
        if not replay:
            with (folder/'actions.npy').open('xb') as f:
                np.save(f,u,allow_pickle=False)
            save(folder/'primary.json',data)
            return key
        need(encode(data)+b'\n' == (folder/'primary.json').read_bytes(),'different replay')
        row = dict(key=key,physical=data,replay=sha(encode(data)))
        save(folder/'receipt.json',row)
        return row
    except Exception:
        (folder/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def report(rows, planned, protocol=geo.PROTOCOL):
    need(len(rows)==len(planned) and len({r['key'] for r in rows})==len(rows),'missing or repeated case')
    total = Counter()
    arenas = {room:Counter() for room in bank.ARENAS}
    counts = {name:Counter() for name in bank.TARGETS}
    graphs, semantics, cases = Counter(), set(), []
    for (job,goal),row in zip(planned,rows,strict=True):
        need(set(row)=={'key','physical','replay'} and row['key']==identity(job,goal)
             and row['replay']==sha(encode(row['physical'])),'replay/identity drift')
        scene = bank.SCENES[job['scene']]
        data = row['physical']
        scores = score(goal,data)
        total.update(scores)
        arenas[scene.arena].update(scores)
        for item,events in zip((scene.a,scene.b),data['events'],strict=True):
            counts[item].update(n=1,gripped=int(events[0] is not None),lifted=int(events[1] is not None),
                                carried=int(events[2] is not None))
        if scores['witnessed']:
            graphs[scene.id] += 1
            semantics.add(scene.detail(goal)['semantic_id'])
            cases.append([scene.id,job['init'],goal])
    summary = dict(total=total,by_arena=arenas,by_item=counts,graphs_with_witness=len(graphs),
                   graphs_both=sum(n==2 for n in graphs.values()),distinct_semantics=len(semantics),
                   witnesses=cases,replays=len(rows),control_ticks=STEPS*len(rows),policy_calls=0)
    return dict(protocol=protocol,privileged=True,rule=RULE,screen=geo.SCREEN,rows=rows,summary=summary)


def run(root, workers, stack, planned, protocol=geo.PROTOCOL):
    root.mkdir(parents=True)
    need(configure(root)==stack,'wrong runtime')
    geo.jaw.verify_robot()
    save(root/'plan.json',[identity(*j) for j in planned])
    # Use disjoint process pools so no simulator process replays its own commands.
    ctx = multiprocessing.get_context('spawn')
    def phase(phase_jobs, replay):
        with ProcessPoolExecutor(max_workers=min(workers,len(phase_jobs)),mp_context=ctx) as pool:
            values = []
            for k, result in enumerate(pool.map(one,[(root,*job,replay) for job in phase_jobs]),1):
                values.append(result)
                print('REPLAY' if replay else 'PRIMARY',k,len(phase_jobs),flush=True)
        return values
    one((root,*planned[0],False))
    rows = phase(planned[:1],True)
    if len(planned)>1:
        phase(planned[1:],False)
        rows.extend(phase(planned[1:],True))
    doc = report(rows,planned,protocol)
    save(root/'witnesses.json',doc)
    print(doc['summary']['total'])


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--verify',type=Path)
    ap.add_argument('--workers',type=int,choices=range(1,5),default=4)
    args = ap.parse_args()
    if args.run:
        os.environ.update(CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
        run(args.run.resolve(),args.workers,*schedule())
    else:
        raw = args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc = report(json.loads(raw)['rows'],schedule()[1])
        need(encode(doc)+b'\n' == raw,'altered report')
        print(sha(raw),doc['summary']['total'],doc['summary']['by_arena'])
