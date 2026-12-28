"""Paired low-workspace handover gate. No task registry, policy, redraws or camera retries."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import math
import os
from pathlib import Path
import re
import traceback

import numpy as np

import plan187 as p
from plan187 import HERE, encode, low, need, read, save, sha
import vla_diag_atlas_admission as admission
from native_reset import BRANCHES, NEUTRAL, configure, engine, measure, passed, seed
from reset_census import prior
from sightlines import motion, visibility
from verify_reset import check_fields

PLAN = '66fc5b55eb67d824d26a4d952ac4361c4aa4691c1580ba589384f00b1f757c6d'
# Support geom, top height, nominal sampler z, robot base and agentview origins in metres.
WORLD = {'coffee_table':('coffee_table_collision',.424,.41,[-.51,0.,.41],[1.5,0.,.9]),
         'floor':('floor',0.,-.035,[-.6,0.,0.],[.8966,0.,.65])}


@lru_cache(None)
def roster():
    plan,pin = p.locked()
    parser = p.ROOT/'libero/libero/envs/bddl_utils.py'
    need(pin==PLAN and plan['goals']==list(BRANCHES) and plan['pilot']==4 and
         read(HERE/'native.json')==dict(plan=pin,manifest=plan['manifest'],bddl='1.0.1',parsed=5400,
             parser=sha(parser.read_bytes().replace(b'\r\n',b'\n')),physical_trials=0),'different candidates or parser')
    return plan['jobs']


def scene(k):
    need(type(k) is int and 0<=k<len(roster()),'bad slot')
    return low.SCENES[roster()[k]['scene']]


def contact_sets(pairs,owners,support_id):
    resting,touched = set(),set()
    for x,y in pairs:
        for a,b in ((x,y),(y,x)):
            obj = int(owners[a])
            if 0<=obj<5:
                if b==support_id:
                    resting.add(obj)
                if owners[b]==5:
                    touched.add(obj)
    return resting,touched


def observe(env,s):
    start = s.start(0)
    e = env.env
    seed(start['seed'])
    e.reset()
    m,d = env.sim.model._model,env.sim.data._data
    names = [o+'_1' for o in s.objects]
    ids = [int(e.obj_body_id[n]) for n in names]
    robot = m.body(e.robots[0].robot_model.root_body).id
    roots = ids+[robot]
    need(len(set(roots))==6 and min(roots)>0,'invalid object ownership')
    owner = np.full(m.nbody,-1,dtype=int)
    for b in range(1,m.nbody):
        owner[b] = roots.index(b) if b in roots else owner[m.body_parentid[b]]
    owners = owner[m.geom_bodyid]
    floor = m.geom(WORLD[s.arena][0]).id
    need(owners[floor]==-1 and np.allclose(d.geom_xmat[floor,2::3],[0,0,1]),'non-horizontal support')
    top = d.geom_xpos[floor,2]+(m.geom_size[floor,2] if s.arena=='coffee_table' else 0.)
    cam = m.camera('agentview').id
    frame = dict(surface=m.geom(floor).name,top=float(top),offset=list(map(float,e.workspace_offset)),
                 base=d.xpos[robot].tolist(),camera=d.cam_xpos[cam].tolist(),rotation=d.cam_xmat[cam].tolist())
    atoms = [s.detail(g)['predicates'][0] for g in ('ap','ar','bp','br')]
    pos,rot,xy,axes = [],[],[],[]
    contacts,truth,robot_contacts = set(),set(),set()
    counts = [0]*5
    trace = sha256()
    for t in range(31):
        if t:
            e.step(np.array(NEUTRAL))
        state = np.asarray(env.get_sim_state(),dtype='<f8')
        need(np.isfinite(state).all() and not d.warning.number.any(),'invalid physics')
        if t:
            trace.update(state.tobytes())
        else:
            initial = sha(state.tobytes())
        xy.append(1000*(d.xpos[ids,:2]-np.asarray(e.workspace_offset)[:2]))
        axes.append(d.xmat[ids,2::3].copy())
        rests,hits = contact_sets((d.contact[i].geom for i in range(d.ncon)),owners,floor)
        robot_contacts.update(hits)
        if t<20:
            continue
        for idx in rests:
            counts[idx] += 1
        pos.append(d.xpos[ids].copy())
        rot.append(d.xquat[ids].copy())
        for a,b in combinations(range(5),2):
            if e.object_states_dict[names[a]].check_contact(e.object_states_dict[names[b]]):
                contacts.add((a,b))
        truth.update(i for i,atom in enumerate(atoms) if e._eval_predicate(atom))
    state_row = dict(**measure(pos,rot,e.workspace_offset[2]),contact=sorted(map(list,contacts)),
                     true_predicates=sorted(truth),end=sha(state.tobytes()),trace=trace.hexdigest())
    return dict(state=state_row,initial=initial,frame=frame,support_ticks=counts,final_support=sorted(rests),
                robot_contacts=sorted(robot_contacts),hits=visibility(m,d,ids),
                **motion(xy,axes,[start['slots_mm'][o] for o in s.objects]))


def cpu(s,work):
    result = []
    for goal in BRANCHES:
        branch = work/goal
        branch.mkdir()
        path,key = admission.task_file(s,0,goal,branch)
        env = None
        try:
            env = engine(path,key)
            row = observe(env,s)
        except Exception as exc:
            (branch/'failure.txt').write_text(traceback.format_exc(),encoding='utf8')
            row = dict(exception=type(exc).__name__)
        finally:
            if env is not None:
                env.close()
        save(branch/'receipt.json',row)
        result.append(row)
    return result


def indices(xs):
    need(type(xs) is list and xs==sorted(set(xs)) and all(type(x) is int and 0<=x<5 for x in xs),'object indices')


def check(s,x):
    if 'exception' in x:
        need(set(x)=={'exception'} and re.fullmatch('[A-Za-z_][A-Za-z_0-9]*',x['exception']),'exception name')
        return ['exception:'+x['exception']]
    need(set(x)=={'state','initial','frame','support_ticks','final_support','robot_contacts','hits',
                  'drift_mm','tilt_deg','slot_mm','not_nearest'} and re.fullmatch('[a-f0-9]{64}',x['initial']),
         'unexpected branch fields')
    state = x['state']
    check_fields([dict(start_id=s.start(0)['start_id'],branches=[state,state])])
    why = [k for k in ('moving','off_surface','contact','true_predicates') if state[k]]
    need(passed(state)==(not why),'reset gate mismatch')
    for k,limit in (('drift_mm',25),('tilt_deg',20),('slot_mm',35)):
        v = x[k]
        need(len(v)==5 and all(type(a) is float and math.isfinite(a) and a>=0 for a in v) and
             (k!='tilt_deg' or max(v)<=180),k)
        if max(v)>limit:
            why.append(k)
    for k in ('not_nearest','robot_contacts'):
        indices(x[k])
        if x[k]:
            why.append(k)
    hits = x['hits']
    need(len(hits)==5 and all(type(i) is int and 0<=i for i in hits) and sum(hits)<=96**2,'ray counts')
    if min(hits[:4])<12:
        why.append('sightline')
    indices(x['final_support'])
    counts = x['support_ticks']
    need(len(counts)==5 and all(type(a) is int and int(i in x['final_support'])<=a<=10+int(i in x['final_support'])
                                for i,a in enumerate(counts)),'support counts')
    if len(x['final_support'])!=5:
        why.append('support')
    geom,top,offset,base,cam = WORLD[s.arena]
    f = x['frame']
    need(set(f)=={'surface','top','offset','base','camera','rotation'} and type(f['top']) is float and
         math.isfinite(f['top']) and all(len(f[k])==n and all(type(v) is float and math.isfinite(v) for v in f[k])
         for k,n in (('offset',3),('base',3),('camera',3),('rotation',9))),'world fields')
    r = np.array(f['rotation']).reshape(3,3)
    need(np.allclose(r@r.T,np.eye(3),rtol=0,atol=1e-6) and np.linalg.det(r)>0,'camera orientation')
    if f['surface']!=geom or not np.allclose([f['top'],*f['offset'],*f['base'],*f['camera']],
                                            [top,0.,0.,offset,*base,*cam],rtol=0,atol=1e-6):
        why.append('workspace')
    return why


def inspect(k,entry,parent=None):
    s = scene(k)
    start = roster()[k]['start_id']
    need(set(entry)=={'slot','start','branches'} and type(entry['slot']) is int and entry['slot']==k and
         entry['start']==start and len(entry['branches'])==2,'unbound start')
    a,b = entry['branches']
    if parent is not None:
        need(not inspect(k,parent),'rejected parent')
        return admission.camera.gpu_check(parent['branches'][0]['state'],[a,b])
    reasons = check(s,a)+check(s,b)
    if encode(a)!=encode(b):
        reasons.append('branch_mismatch')
    return sorted(set(reasons))


def panel(rows,pilot=True,parent=None):
    stop = 4 if pilot else len(roster())
    stage = 'cpu' if parent is None else 'egl'
    if parent is None:
        expected = list(range(stop))
    else:
        need(encode(parent)==encode(panel(parent['rows'],pilot)),'invalid CPU parent')
        expected = parent['passed']
    need([r['slot'] for r in rows]==expected,'coverage or order mismatch')
    passed_slots,rejected = [],{}
    for k,row in zip(expected,rows,strict=True):
        why = inspect(k,row,None if parent is None else parent['rows'][k])
        if why:
            rejected[str(k)] = why
        else:
            passed_slots.append(k)
    return dict(plan=PLAN,stage=stage,pilot=pilot,parent=None if parent is None else sha(encode(parent)),
                rows=rows,passed=passed_slots,rejected=rejected,policy_calls=0)


def slots(shard):
    need(type(shard) is int and -1<=shard<8,'unregistered shard')
    return list(range(4)) if shard<0 else list(range(4+shard,180,8))


def run(root,shard,gpu=None,cpu_pin=None,pilot_pin=None):
    jobs = roster()
    ids = slots(shard)
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and (gpu is None)==(cpu_pin is None) and
         (shard<0)==(pilot_pin is None),'device or stage mismatch')
    root = root.resolve()
    pilot = shard<0
    stage = 'cpu' if gpu is None else 'egl'
    folder = root/stage
    if pilot:
        if gpu is None:
            root.mkdir()
        folder.mkdir()
    if gpu is not None:
        parent = read(root/('cpu_pilot.json' if pilot else 'cpu.json'))
        need(cpu_pin==sha(encode(parent)) and parent==panel(parent['rows'],pilot),'CPU parent drift')
        ids = [i for i in ids if i in parent['passed']]
    else:
        parent = None
    if not pilot:
        first = read(root/(stage+'_pilot.json'))
        base = panel(parent['rows'][:4]) if parent else None
        need(sha(encode(first))==pilot_pin and first==panel(first['rows'],True,base),'pilot drift')
    session = folder/f'session-{shard}'
    session.mkdir()
    need(configure(session)==prior()['stack'] and p.verify_assets()==read(HERE/'plan.json')['assets'],
         'stack or asset drift')
    context = admission.camera.exclusive_device(gpu) if gpu is not None and ids else nullcontext()
    rows = []
    with context as egl:
        for k in ids:
            work = folder/str(k)
            work.mkdir()
            ticket = dict(slot=k,start=jobs[k]['start_id'])
            save(work/'ticket.json',dict(ticket,plan=PLAN,stage=stage,goals=BRANCHES))
            if parent:
                need(read(root/'cpu'/f'{k}.json')==parent['rows'][k],'individual CPU receipt drift')
                branches = admission.measure_gpu(scene(k),0,work,egl,goals=BRANCHES)
            else:
                branches = cpu(scene(k),work)
            entry = dict(ticket,branches=branches)
            save(folder/f'{k}.json',entry)
            why = inspect(k,entry,parent['rows'][k] if parent else None)
            print(stage,k,jobs[k]['scene'],why,sha(encode(entry)),flush=True)
            rows.append(entry)
            if any(reason.startswith('exception:') for reason in why):
                raise RuntimeError('stop after recorded environment exception')
    if pilot:
        doc = panel(rows,True,parent)
        save(root/(stage+'_pilot.json'),doc)
        print('SEALED',sha(encode(doc)),doc['passed'],doc['rejected'])
    else:
        save(folder/f'shard-{shard}.json',rows)


def merge(root,stage,pilot_pin,cpu_pin=None):
    need(stage in ('cpu','egl') and (stage=='cpu')==(cpu_pin is None),'stage or CPU pin')
    parent = read(root/'cpu.json') if stage=='egl' else None
    if parent:
        need(sha(encode(parent))==cpu_pin and parent==panel(parent['rows'],False),'wrong CPU panel')
    first = read(root/(stage+'_pilot.json'))
    need(sha(encode(first))==pilot_pin and first==panel(first['rows'],True,panel(parent['rows'][:4]) if parent else None),
         'pilot changed')
    rows = list(first['rows'])
    folder = root/stage
    for shard in range(8):
        part = read(folder/f'shard-{shard}.json')
        need([r['slot'] for r in part]==[k for k in slots(shard) if not parent or k in parent['passed']],
             'shard mismatch')
        rows.extend(part)
    rows.sort(key=lambda r:r['slot'])
    for r in rows:
        k = r['slot']
        need(encode(r)==encode(read(folder/f'{k}.json')) and
             read(folder/str(k)/'ticket.json')==dict(slot=k,start=r['start'],plan=PLAN,stage=stage,goals=list(BRANCHES)),
             'stored receipt or ticket mismatch')
    doc = panel(rows,False,parent)
    save(root/(stage+'.json'),doc)
    print('SEALED',sha(encode(doc)),len(doc['passed']),len(doc['rejected']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument('--shard',type=int)
    action.add_argument('--merge',choices=['cpu','egl'])
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--cpu-pin')
    ap.add_argument('--pilot-pin')
    args = ap.parse_args()
    if args.merge:
        need(args.gpu is None,'merge is CPU-only')
        merge(args.root,args.merge,args.pilot_pin,args.cpu_pin)
    else:
        run(args.root,args.shard,args.gpu,args.cpu_pin,args.pilot_pin)
