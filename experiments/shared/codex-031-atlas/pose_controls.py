"""AT09b: privileged initial geometry, real pose tools, no model and no state edits."""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np

from bank_audit import HERE, bank, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import policy_smoke as smoke
from vla_diag_atlas_rua import Exam, RGB, ToolError, VERSION
from vla_diag_atlas_session import (ATOMS, TransferRecorder, atom_codes, check_sim_healthy,
                                    terminal_readout)

PROTOCOL = 'AT09b-pose-transport-controls-v1'
PREFIX = 140
N = 280
PLAN = [(i, g) for i in range(5) for g in ('ap','ar','bp','br')]


def request(i,g):
    return smoke.Trial(smoke.SCENE.id,i,g)


def key(t):
    return t.key(policy=PROTOCOL,adapter=VERSION,budget=N,reset_seed=0)


def vertical(axis, current):
    """Downward hand, closing along world Y (box short edge). Choose the nearer wrist roll."""
    need(abs(axis[2])<1e-5 and .02<np.linalg.norm(axis)<.12, 'finger axis')
    angle = math.atan2(axis[1],axis[0])/2 + math.pi/4
    choices = [[0., math.cos(a), math.sin(a), 0.] for a in (angle,angle+math.pi/2)]
    return max(choices,key=lambda q:abs(np.dot(q,current)))


def geometry(rec, target, dest):
    # Calibration ONLY. Neither this function nor its outputs are available to agents.
    r,m,d = rec.native.robots[0],rec.m,rec.d
    pads = [m.geom(r.gripper.naming_prefix+f'finger{n}_pad_collision').id for n in (1,2)]
    hand = m.body(r.robot_model.eef_name).id
    axis = d.xmat[hand].reshape(3,3).T @ (d.geom_xpos[pads[0]]-d.geom_xpos[pads[1]])
    q = vertical(axis, d.xquat[hand])
    source = d.xpos[rec.bodies[target]].copy()
    receiver = d.xpos[rec.bodies[dest]].copy()
    need(abs(d.xmat[rec.bodies[target],4])>.99, 'box not aligned')
    # The two fixed horizontal HOPE collision boxes in the registered scene.
    floor = source[2] - (0.01371-0.00063 if target=='chocolate_pudding_1' else 0.008936)
    return source[:2],receiver[:2],floor,q


def program(src, dst, floor, q, basket):
    """14 x 20 feedback ticks: two destinations share the first 140 physical ticks."""
    high = .215
    # EE grip site is below the pad centre; keep the fingertips off the tabletop.
    pick = .0125
    for height,opening in ((high,1),(high,1),(.077,1),(pick,1),(pick,0),(.090,0),(high,0)):
        yield [*src.tolist(),float(floor+height),*q,opening]
    for part in (1/3,2/3,1.):
        xy = src + part*(dst-src)
        yield [*xy.tolist(),float(floor+high),*q,0]
    release = .167 if basket else .063
    for height,opening in ((release,0),(release,1),(high,1),(high,1)):
        yield [*dst.tolist(),float(floor+height),*q,opening]


async def execute(api, targets):
    keys = ['exam/frame','exam/step_budget','view/arms','exam/simulation_time_s']
    need(not set(api.policy_available_keys).intersection(RGB),'unexpected RGB')
    try:
        await api.read([keys[0],RGB[0]])
    except ToolError as exc:
        need(exc.code=='PERMISSION_DENIED','camera profile error')
    else:
        raise ValueError('unexpected pixels')
    receipts = []
    for k,target in enumerate(targets):
        current,ref = (await api.read(keys,capture_ref=True)).result
        start,end = 20*k,20*(k+1)
        need(current['exam/frame']==start and current['exam/step_budget']['remaining']==N-start,'schedule drift')
        call = await api.action(groups={'right_ee':{'action_type':'pose','values':target}},
                                decision_basis={'ref':ref,'source':'explicit'},steps=20)
        record = call.result.copy()
        after = (await api.read(keys,ref=record.pop('observation_ref'))).result
        status = (await api.request.status(call.id)).result
        need(status['status']=='completed' and status['receipt']==record and record['execution_state']=='executed'
             and record['executed_steps']==20 and record['decision_frame']==record['start_frame']==start
             and record['end_frame']==after['exam/frame']==end and after['exam/simulation_time_s']==end/20
             and after['exam/step_budget']==record['budget_after'] and record['budget_before']==current['exam/step_budget']
             and after['exam/step_budget']['remaining']==N-end,'bad receipt or read-after-write')
        receipts.append([start,record['executed_steps'],end,N-end])
    need(len(receipts)==14,'program length')
    return receipts


def motion(points, contacts, name):
    positions=np.asarray(points)
    need(positions.shape==(len(contacts)+1,3) and np.isfinite(positions).all(),'missing motion')
    first_lift = first_carry = None
    streak=0
    for tick,mask in enumerate(contacts,1):
        streak = streak+1 if mask.get(name)==3 else 0
        if streak>=3 and positions[tick,2]-positions[0,2]>=.03:
            first_lift = first_lift or tick
            if np.linalg.norm(positions[tick,:2]-positions[0,:2])>=.10:
                first_carry = first_carry or tick
    return dict(lifted=first_lift,carried=first_carry)


def episode(env,t,actions=None,*,targets=None):
    """Replay takes precedence. AT09b alone uses the privileged planner."""
    rec = TransferRecorder(env,t.scene_id,t.goal,N)
    target,dest = map(bank.inst,t.scene.assignments(t.goal)[0])
    states,commands,codes = [],[],[]
    def step(u):
        need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and abs(u).max()<=1,'command')
        commands.append(u.copy())
        raw,_,_,_ = env.env.step(u.copy())
        check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
        rec.tick(u[-1])
        if len(states)>N-10: codes.append(atom_codes(env,rec,t.scene))
        return raw
    if actions is None:
        api = Exam(t.prompt,env.env._get_observations(),step,budget=N,rgb=False)
        if targets is None:
            targets=program(*geometry(rec,target,dest),t.goal[1]=='r')
        receipts = asyncio.run(execute(api,targets))
    else:
        receipts = None
        need(actions.shape==(N,7),'wrong replay length')
        for u in actions: step(u)
    need(len(states)==len(commands)==N,'wrong budget')
    array = np.array(commands,dtype='<f4')
    proc = rec.finish()
    clock = proc.pop('clock')['full']
    need(abs(clock['sim_s']-14.)<1e-6 and clock['complete_calls']==0,'unexpected clock')
    traj = [p[:3] for p in rec.poses[target]]
    endpoints = terminal_readout(codes,None)
    result = dict(process=proc,endpoint=endpoints,motion=motion(traj,rec.fingers,target),
                  commands=sha(array.tobytes()),states=sha(encode(states)),
                  prefix=[sha(array[:PREFIX].tobytes()),sha(encode(states[:PREFIX]))])
    return result,receipts,array


def run_one(root,index,replay=False,*,targets=None,make_key=key,runner=__file__):
    if make_key is not key and not replay:
        need(targets is not None,'public planner must supply targets')
    t = request(*PLAN[index])
    folder = root/make_key(t)
    if not replay:
        folder.mkdir()
        save(folder/'lock.json',dict(key=make_key(t),index=index))
        with (folder/'episode.bddl').open('xb') as f:
            f.write(t.scene.compile(t.init,t.goal)[1].encode())
    else:
        need(not (folder/'replay.json').exists(),'replay exists')
    env = smoke.handover(t,folder,None)
    try:
        commands = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        data,receipts,actions = episode(env,t,commands,targets=targets)
    finally:
        env.close()
    if replay:
        need(encode(data)==(folder/'primary.json').read_bytes().rstrip(),'physical replay mismatch')
        save(folder/'replay.json',sha(encode(data)))
        return
    with (folder/'actions.npy').open('xb') as f:
        np.save(f,actions,allow_pickle=False)
    save(folder/'primary.json',data)
    subprocess.run([sys.executable,str(Path(runner).resolve()),'--replay',str(root),'--index',str(index)],
                   check=True,timeout=150)
    replay_sha = json.loads((folder/'replay.json').read_bytes())
    need(replay_sha==sha(encode(data)),'missing replay')
    row = dict(key=make_key(t),init=t.init,goal=t.goal,receipts=receipts,physical=data,replay=replay_sha)
    save(folder/'receipt.json',row)
    print('VERIFIED',index,flush=True)
    return row


def scores(row):
    data = row['physical']
    s = data['process']
    term = s['terminal']
    m = data['motion']
    g = row['goal']
    return dict(n=1,touch=term['touch_first'] is not None,grasp=term['grasp_first'] is not None,
                lifted=m['lifted'] is not None,carried=m['carried'] is not None,
                released=s['targets_released'],strict=term['strict'],tolerant=s['quality']['tolerant'],
                supported=data['endpoint']['supported'][g],followed=term['followed'],
                strict20=term['strict20'] is True, other_run3=term['other_run3'])


def check_row(i,g,r,make_key=key):
    t = request(i,g)
    need(set(r)=={'key','init','goal','receipts','physical','replay'} and (r['init'],r['goal'])==(i,g)
         and r['key']==make_key(t),'unexpected control')
    need(r['receipts']==[[x,20,x+20,N-x-20] for x in range(0,N,20)],'action count')
    p = r['physical']
    need(set(p)=={'process','endpoint','motion','commands','states','prefix'} and len(p['prefix'])==2
         and all(re.fullmatch('[a-f0-9]{64}',s) for s in (p['commands'],p['states'],*p['prefix']))
         and r['replay']==sha(encode(p)),'unsigned or incomplete replay')
    term = p['process']['terminal']
    end = p['endpoint']
    need(len(end['window'])==4 and all(re.fullmatch('[0123]{10}',x) for x in end['window']),'window')
    need(end==terminal_readout([[int(x) for x in v] for v in zip(*end['window'])],None)
         and term['goal_maintained']==end['predicates'][g] and term['horizon']==N,'endpoint drift')
    times = [term['touch_first'],term['grasp_first'],p['motion']['lifted'],p['motion']['carried']]
    prev=1
    for stamp in times:
        if stamp is not None: need(type(stamp) is int and prev<=stamp<=N,'event order')
        prev = stamp if stamp is not None else N+1


def report(rows):
    need(len(rows)==20,'incomplete panel')
    groups = {}
    for (i,g),r in zip(PLAN,rows,strict=True):
        check_row(i,g,r)
        for label in ('all',g):
            total = groups.setdefault(label,{})
            for k,v in scores(r).items(): total[k]=total.get(k,0)+int(v)
    matches=opp=0
    for a,b in zip(rows[::2],rows[1::2],strict=True):
        match = a['physical']['prefix']==b['physical']['prefix']
        matches+=match
        opp+=match and all(scores(r)['strict'] and scores(r)['supported'] and
                          not r['physical']['endpoint']['predicates'][alt['goal']] for r,alt in ((a,b),(b,a)))
    summary = dict(groups=groups,paired=10,equal_prefix=matches,discriminating=opp,policy_calls=0,
                   action_receipts=sum(len(r['receipts']) for r in rows),cpu_replays=len(rows))
    return dict(protocol=PROTOCOL,interface=VERSION,privileged=True,reset_pin=smoke.CAMERA,
                summary=summary,rows=rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group=ap.add_mutually_exclusive_group(required=True)
    for k in ('run','replay','verify'): group.add_argument('--'+k,type=Path)
    ap.add_argument('--index',type=int,choices=range(len(PLAN)))
    args=ap.parse_args()
    if args.verify:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        data=report(json.loads(raw)['rows'])
        need(encode(data)+b'\n'==raw,'summary drift')
        print(sha(raw),data['summary'])
        return
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    if args.replay:
        need(args.index is not None,'missing index')
        run_one(args.replay,args.index,True)
        return
    root=args.run.resolve()
    root.mkdir(parents=True,exist_ok=False)
    need(configure(root)==prior()['stack'],'simulator mismatch')
    ids=[key(request(*item)) for item in PLAN]
    need(len(set(ids))==20,'duplicate request')
    save(root/'plan.json',ids)
    result=report([run_one(root,k) for k in range(len(PLAN))])
    save(root/'pose_controls.json',result)
    print('All registered controls verified')


if __name__=='__main__': main()
