"""One-shot policy-free paired resets on four native tables, with direct support evidence."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import math
from multiprocessing import get_context
import os
from pathlib import Path
import re
import traceback

import numpy as np

import plan264 as p
from plan264 import HERE, encode, need, read, save, sha
import gate187 as g

PLAN = '2ffc5e122053b7ecbdd0842469f885de10cfbad9a45663f90fc13702922103ae'
# Static body, top (not sampler height), sampler offset, robot XY, rounded camera origin.
STANDARD = ('table',.9,[0.,0.,.9],[-.66,0.],[.6586,0.,1.6104])
WORLD = {'main':STANDARD,'kitchen':STANDARD,
         'living':('living_room_table_col',.43676,[0.,0.,.41],[-.51,0.],[.6066,0.,.96]),
         'study':('study_table',.88513,[-.2,0.,.867],[-.75,0.],[.4586,0.,1.6104])}


@lru_cache(None)
def roster():
    doc,pin = p.locked()
    need(pin==PLAN and p.GOALS==g.BRANCHES and doc['pilot']==4 and
         read(HERE/'native.json')==dict(plan=pin,parser=sha(p.PARSER.read_bytes().replace(b'\r\n',b'\n')),
             bddl='1.0.1',parsed=360,physical_trials=0,policy_calls=0),'parser or roster changed')
    return doc['jobs']


def scene(i):
    need(type(i) is int and 0<=i<len(roster()),'not a registered graph')
    return p.tables.SCENES[roster()[i]['scene']]


def ticket(i,stage='cpu'):
    scene(i)
    need(stage in ('cpu','egl'),'stage')
    j = roster()[i]
    return dict(plan=PLAN,stage=stage,slot=i,start=j['start_id'],tasks=j['tasks'])


def flat_top(position,rotation,half):
    # Local Z is not world Z on the study and living-room assets.
    r = np.asarray(rotation).reshape(3,3)
    extent = np.abs(r[2])
    if not np.isclose(extent.max(),1.,atol=1e-8,rtol=0):
        return None
    return float(position[2]+extent@np.asarray(half))


def table_geoms(m,d,owners,room):
    import mujoco as mj
    body,z,*_ = WORLD[room]
    b = m.body(body).id
    need(b>0 and m.body_weldid[b]==0,'not a static table')
    pads = {}
    for i in np.flatnonzero(m.geom_bodyid==b).tolist():
        if (owners[i]!=-1 or m.geom_type[i]!=mj.mjtGeom.mjGEOM_BOX or m.geom_group[i]!=0
                or not (m.geom_contype[i] or m.geom_conaffinity[i])):
            continue
        if body=='table' and m.geom(i).name!='table_collision':
            continue
        top = flat_top(d.geom_xpos[i],d.geom_xmat[i],m.geom_size[i])
        if top is not None and abs(top-z)<1e-6:
            pads[i] = top
    need(len(pads)==(5 if room=='living' else 1),'unrecognized supporting geometry')
    return pads


def contacts(rows,owners,pads):
    resting,robot = set(),set()
    for c in rows:
        a,b = map(int,c.geom)
        for x,y,sign in ((a,b,-1),(b,a,1)):
            k = int(owners[x])
            if not 0<=k<5:
                continue
            if owners[y]==5:
                robot.add(k)
            # Contact normal points from geom 1 to geom 2. Side and underside
            # contacts do not support the object, even on the correct body.
            if y in pads and sign*c.frame[2]>0 and abs(c.pos[2]-pads[y])<=.005:
                resting.add(k)
    return sorted(resting),robot


def observe(env,s):
    start = s.start(0)
    e = env.env
    g.seed(start['seed'])
    e.reset()
    m,d = env.sim.model._model,env.sim.data._data
    names = [o+'_1' for o in s.objects]
    ids = [int(e.obj_body_id[n]) for n in names]
    robot = m.body(e.robots[0].robot_model.root_body).id
    roots = ids+[robot]
    need(len(set(roots))==6 and min(roots)>0,'invalid roots')
    owner = np.full(m.nbody,-1,dtype=int)
    for i in range(1,m.nbody):
        owner[i] = roots.index(i) if i in roots else owner[m.body_parentid[i]]
    owners = owner[m.geom_bodyid]
    pads = table_geoms(m,d,owners,s.arena)
    cam = m.camera('agentview').id
    frame = dict(body=m.body(int(m.geom_bodyid[min(pads)])).name,tops=list(pads.values()),
                 offset=list(map(float,e.workspace_offset)),base=d.xpos[robot].tolist(),
                 camera=d.cam_xpos[cam].tolist(),rotation=d.cam_xmat[cam].tolist())
    atoms = [s.detail(k)['predicates'][0] for k in ('ap','ar','bp','br')]
    pos,rot,xy,axes,support = [],[],[],[],[]
    pairs,truth,touch = set(),set(),set()
    trace = sha256()
    for t in range(31):
        if t:
            e.step(np.array(g.NEUTRAL))
        state = np.asarray(env.get_sim_state(),dtype='<f8')
        need(np.isfinite(state).all() and not d.warning.number.any(),'invalid physics')
        if t:
            trace.update(state.tobytes())
        else:
            initial = sha(state.tobytes())
        xy.append(1000*(d.xpos[ids,:2]-np.asarray(e.workspace_offset)[:2]))
        axes.append(d.xmat[ids,2::3].copy())
        rests,hits = contacts((d.contact[k] for k in range(d.ncon)),owners,pads)
        touch.update(hits)
        if t<20:
            continue
        support.append(rests)
        pos.append(d.xpos[ids].copy())
        rot.append(d.xquat[ids].copy())
        for a,b in combinations(range(5),2):
            if e.object_states_dict[names[a]].check_contact(e.object_states_dict[names[b]]):
                pairs.add((a,b))
        truth.update(i for i,atom in enumerate(atoms) if e._eval_predicate(atom))
    row = dict(**g.measure(pos,rot,e.workspace_offset[2]),contact=sorted(map(list,pairs)),
               true_predicates=sorted(truth),end=sha(state.tobytes()),trace=trace.hexdigest())
    return dict(initial=initial,frame=frame,state=row,support=support,robot_contacts=sorted(touch),
                hits=g.visibility(m,d,ids),**g.motion(xy,axes,[start['slots_mm'][o] for o in s.objects]))


def check(s,x):
    need(set(x)=={'initial','frame','state','support','robot_contacts','hits','drift_mm','tilt_deg','slot_mm',
                  'not_nearest'} and re.fullmatch('[a-f0-9]{64}',x['initial']),'branch fields')
    state = x['state']
    g.check_fields([dict(start_id=s.start(0)['start_id'],branches=[state,state])])
    why = [k for k in ('moving','off_surface','contact','true_predicates') if state[k]]
    need(g.passed(state)==(not why) and all(type(state[k]) is float and math.isfinite(state[k])
                                           for k in ('mm','degrees')),'physical fields')
    for k,limit in (('drift_mm',25),('tilt_deg',20),('slot_mm',35)):
        v = x[k]
        need(len(v)==5 and all(type(a) is float and math.isfinite(a) and a>=0 for a in v)
             and (k!='tilt_deg' or max(v)<=180),k)
        if max(v)>limit:
            why.append(k)
    for k in ('robot_contacts','not_nearest'):
        g.indices(x[k])
        if x[k]:
            why.append(k)
    need(len(x['support'])==11,'support window')
    for resting in x['support']:
        g.indices(resting)
    if any(len(resting)!=5 for resting in x['support']):
        why.append('continuous_support')
    h = x['hits']
    need(len(h)==5 and all(type(v) is int and v>=0 for v in h) and sum(h)<=96**2,'ray counts')
    if min(h[:4])<12:
        why.append('sightline')
    body,z,offset,base,cam = WORLD[s.arena]
    f = x['frame']
    sizes = dict(offset=3,base=3,camera=3,rotation=9,tops=5 if s.arena=='living' else 1)
    need(set(f)==set(sizes)|{'body'} and all(len(f[k])==n and all(type(a) is float and math.isfinite(a)
         for a in f[k]) for k,n in sizes.items()),'world fields')
    r = np.array(f['rotation']).reshape(3,3)
    need(np.allclose(r@r.T,np.eye(3),rtol=0,atol=1e-6) and np.linalg.det(r)>0,'camera orientation')
    need(f['body']==body and np.allclose(f['tops'],z,atol=1e-6,rtol=0) and
         np.allclose(f['offset']+f['base'][:2],offset+base,atol=1e-6,rtol=0) and
         np.allclose(f['camera'],cam,atol=1e-4,rtol=0),'workspace changed')
    return why


def inspect(row):
    i = row['ticket']['slot']
    s = scene(i)
    need(set(row)=={'ticket','branches'} and encode(row['ticket'])==encode(ticket(i))
         and len(row['branches'])==2,'ticket or branches')
    a,b = row['branches']
    issues = check(s,a)+check(s,b)
    if encode(a)!=encode(b):
        issues.append('branch_mismatch')
    return sorted(set(issues))


def coverage(passed):
    prior = p.locked()[0]['prior_surfaces']
    n = Counter(t['semantic_id'] for i in passed for t in roster()[i]['tasks'])
    return dict(graphs=len(passed),requests=sum(n.values()),semantic_sets=len(n),
                by_room=dict(Counter(scene(i).arena for i in passed)),
                by_previous_surfaces={str(k):[sum(v==k and n[m]==j for m,v in prior.items())
                    for j in range(5)] for k in range(3)},policy_calls=0,robot_witnesses=0)


def panel(rows,pilot):
    ids = list(range(4 if pilot else len(roster())))
    need(type(pilot) is bool and [r['ticket']['slot'] for r in rows]==ids,'missing, repeated or reordered graph')
    ok,bad = [],{}
    for i,r in enumerate(rows):
        issues = inspect(r)
        if issues:
            bad[str(i)] = issues
        else:
            ok.append(i)
    return dict(plan=PLAN,stage='cpu',pilot=pilot,rows=rows,passed=ok,rejected=bad,**coverage(ok))


def measure(folder,i):
    work = folder/str(i)
    work.mkdir()
    receipt = ticket(i)
    save(work/'ticket.json',receipt)
    need(g.configure(work)==g.prior()['stack'],'physics stack')
    s = scene(i)
    branches = []
    for goal in p.GOALS:
        dest = work/goal
        dest.mkdir()
        path,key = g.admission.task_file(s,0,goal,dest)
        env = None
        try:
            env = g.engine(path,key)
            x = observe(env,s)
            save(dest/'receipt.json',x)
            check(s,x)
            branches.append(x)
        except Exception:
            (dest/'failure.txt').write_text(traceback.format_exc(),encoding='utf8')
            raise
        finally:
            if env is not None:
                env.close()
    row = dict(ticket=receipt,branches=branches)
    save(work/'pair.json',row)
    print('cpu',i,sha(encode(row)),inspect(row),flush=True)
    return row


def run(root,workers,pilot_pin=None):
    root = root.resolve()
    folder = root/'cpu'
    pilot = pilot_pin is None
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and type(workers) is int and 1<=workers<=8,'device or workers')
    need(roster() and p.old.verify_assets()==p.locked()[0]['assets'],'asset digest')
    if pilot:
        root.mkdir()
        folder.mkdir()
        rows,todo = [],list(range(4))
    else:
        prior = read(root/'cpu_pilot.json')
        rows = prior['rows']
        need(sha(encode(prior))==pilot_pin==read(folder/'pilot/complete.json') and
             encode(prior)==encode(panel(rows,True)),'unverified pilot')
        todo = list(range(4,len(roster())))
    need(all(not (folder/str(i)).exists() for i in todo),'prior issue')
    session = folder/('pilot' if pilot else 'remaining')
    session.mkdir()
    save(session/'assigned.json',dict(plan=PLAN,slots=todo,pilot=pilot_pin))
    need(g.configure(session)==g.prior()['stack'],'changed stack')
    with ProcessPoolExecutor(max_workers=workers,mp_context=get_context('spawn')) as pool:
        for k in range(0,len(todo),workers):
            batch = [pool.submit(measure,folder,i) for i in todo[k:k+workers]]
            rows.extend(f.result() for f in batch)
    doc = panel(rows,pilot)
    for i,row in enumerate(rows):
        dest = folder/str(i)
        need(encode(row)==encode(read(dest/'pair.json')) and row['ticket']==read(dest/'ticket.json') and
             all(encode(x)==encode(read(dest/k/'receipt.json')) for k,x in zip(p.GOALS,row['branches'],strict=True)),
             'receipt readback')
    save(root/('cpu_pilot.json' if pilot else 'cpu.json'),doc)
    pin = sha(encode(doc))
    save(session/'complete.json',pin)
    print('SEALED',pin,len(doc['passed']),len(doc['rejected']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--workers',type=int,default=1)
    ap.add_argument('--pilot-pin')
    run(**vars(ap.parse_args()))
