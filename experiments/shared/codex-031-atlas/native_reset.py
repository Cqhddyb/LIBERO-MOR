"""AT02a: native parser and paired reset gate. No policy, CUDA, task bank or initial-state DB."""
from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import version
import itertools
import json
import os
from pathlib import Path
import random
import sys
import traceback

import numpy as np

from bank_audit import HERE, OBJECTS, ROOMS, audit, bank, encode, need, sha

ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
PROTOCOL = 'AT02a-native-reset-v1'
BRANCHES = ('ap-br', 'ar-bp')
NEUTRAL = (0.,0.,0.,0.,0.,0.,-1.)


def save(path, data):
    with path.open('xb') as f:
        f.write(encode(data)+b'\n')


def pairs():
    return [(bank.Scene(room,OBJECTS[2*i],OBJECTS[2*i+1]),i) for room in ROOMS for i in range(5)]


def seed(s):
    random.seed(s)
    np.random.seed(s)


def native_check(m, text, path, parse):
    path.write_bytes(text.encode())
    spec = parse(str(path))
    scene = bank.SCENES[m['scene_id']]
    problem, table, fixture, receiver = ROOMS[scene.arena]
    need(spec['problem_name'] == problem and spec['fixtures'] == {fixture: [table]}, 'problem')
    need(' '.join(spec['language_instruction']) == m['instruction'], 'language')
    need(spec['objects'] == {o:[o+'_1'] for o in scene.objects}, 'objects')
    need(spec['goal_state'] == m['predicates'], 'goals')
    need(spec['obj_of_interest'] == [v for _,t,r in m['predicates'] for v in
          (t,r.removesuffix('_contain_region'))], 'interest')
    need(spec['initial_state'] == [['on',o+'_1',table+'_slot_'+o] for o in scene.objects], 'slots')
    need(len(spec['regions']) == 6 and spec['regions'][receiver+'_1_contain_region']['target'] == receiver+'_1',
         'receiver')
    for key,(x,y) in m['slots_mm'].items():
        region = spec['regions'][table+'_slot_'+key]
        extent = 31 if table == 'main_table' else 2
        rect = [(x-extent)/1000,(y-extent)/1000,(x+extent)/1000,(y+extent)/1000]
        need(region['target'] == table and region['ranges'] == [rect], 'native ranges')


def measure(xyz, quat, table_z):
    x, q = np.asarray(xyz), np.asarray(quat)
    need(x.shape == (11,5,3) and q.shape == (11,5,4) and np.isfinite(x).all() and np.isfinite(q).all(),
         'stability frames')
    norm = np.linalg.norm(q,axis=-1,keepdims=True)
    need(np.allclose(norm,1,rtol=0,atol=1e-5), 'orientation')
    q = q/norm
    shift = 1000*np.linalg.norm(x-x[0],axis=-1)
    angles = np.rad2deg(2*np.arccos(np.clip(np.abs((q*q[0]).sum(-1)),0,1)))
    high = x[:,:,2]-table_z
    return dict(mm=float(shift.max()), degrees=float(angles.max()),
                moving=[i for i in range(5) if shift[:,i].max() > 5 or angles[:,i].max() > 5],
                off_surface=[i for i in range(5) if not np.all((high[:,i] >= -.02) & (high[:,i] <= .22))])


def engine(path, s):
    from libero.libero.envs.env_wrapper import ControlEnv
    seed(s)
    return ControlEnv(bddl_file_name=str(path), use_camera_obs=False, has_renderer=False,
                      has_offscreen_renderer=False, hard_reset=False, control_freq=20,
                      benchmark_distractor_pool=0, image_degradation='none')


def observe(env, scene, s):
    native = env.env
    seed(s)
    native.reset()  # one draw; never retry infeasible layouts inside the legacy wrapper
    names = [o+'_1' for o in scene.objects]
    ids = [native.obj_body_id[n] for n in names]
    atoms = [scene.detail(g)['predicates'][0] for g in ('ap','ar','bp','br')]
    pos, rot = [], []
    contact, true = set(), set()
    trace = hashlib.sha256()
    data = env.sim.data._data
    for tick in range(1,31):
        native.step(np.array(NEUTRAL))
        state = np.asarray(env.get_sim_state(),dtype='<f8')
        need(np.isfinite(state).all() and not data.warning.number.any(), 'physics warning')
        trace.update(state.tobytes())
        if tick < 20:
            continue
        pos.append(data.xpos[ids].copy())
        rot.append(data.xquat[ids].copy())
        for a,b in itertools.combinations(range(len(ids)),2):
            if native.object_states_dict[names[a]].check_contact(native.object_states_dict[names[b]]):
                contact.add((a,b))
        true.update(i for i,atom in enumerate(atoms) if native._eval_predicate(atom))
    return dict(**measure(pos,rot,native.workspace_offset[2]), contact=sorted(map(list, contact)),
                true_predicates=sorted(true), end=sha(state.tobytes()), trace=trace.hexdigest())


def passed(detail):
    return ('exception' not in detail and not any(detail[key] for key in
            ('moving','off_surface','contact','true_predicates')) and
            0 <= detail['mm'] <= 5 and 0 <= detail['degrees'] <= 5)


def verdict(outcomes):
    need(len(outcomes) == 2,'pair length')
    finished = [r for r in outcomes if 'exception' not in r]
    same = len(finished)==2 and finished[0]['end']==finished[1]['end']
    return dict(equal_handover=same, equal_trace=same and finished[0]['trace']==finished[1]['trace'],
                branch_passes=sum(passed(r) for r in outcomes), accepted=same and all(map(passed,outcomes)))


def summarize(rows):
    expected = [scene.start(i)['start_id'] for scene,i in pairs()]
    need([r['start_id'] for r in rows]==expected,'not the 20 registered pairs')
    records=[detail for row in rows for detail in row['branches']]
    criteria=[verdict(r['branches']) for r in rows]
    return dict(groups=len(rows), branches=len(records), exceptions=sum('exception' in r for r in records),
                **{k:sum(c[k] for c in criteria) for k in criteria[0]},
                new_policy_runs=0)


def configure(work):
    os.environ['CUDA_VISIBLE_DEVICES']=''
    config = work/'config'
    config.mkdir()
    (config/'config.yaml').write_text('{}\n',encoding='utf8')
    os.environ['LIBERO_CONFIG_PATH']=str(config.resolve())
    stack = {k:version(k) for k in ('mujoco','robosuite','numpy','bddl')}
    need(stack['mujoco']=='3.4.0' and stack['robosuite']=='1.4.1','sim versions')
    return stack


def run(work):
    work.mkdir(parents=True,exist_ok=False)
    stack = configure(work)
    from libero.libero.envs.bddl_utils import robosuite_parse_problem
    reference = json.loads((HERE/'candidate.json').read_bytes())
    need(audit(bank.rows()) == reference, 'AT01 digest')
    path = work/'generated.bddl'
    count = 0
    for meta, text in bank.rows():
        native_check(meta,text,path,robosuite_parse_problem)
        count+=1
    need(count==5400, 'native coverage')
    print('Native parser:',count,flush=True)
    rows=[]
    for k,(scene,i) in enumerate(pairs()):
        start=scene.start(i)
        branches=[]
        for g in BRANCHES:
            env = None
            try:
                meta,text = scene.compile(i,g)
                path.write_bytes(text.encode())
                env=engine(path,start['seed'])
                result=observe(env,scene,start['seed'])
            except Exception as exc:
                (work/f'{k}-{g}.error').write_text(traceback.format_exc(),encoding='utf8')
                result=dict(exception=type(exc).__name__)
            finally:
                if env is not None:
                    env.close()
            branches.append(result)
        row=dict(start_id=start['start_id'],branches=branches)
        save(work/f'group-{k:02d}.json',row)
        rows.append(row)
        print(k,scene.id,verdict(branches),flush=True)
    doc=dict(protocol=PROTOCOL,bank_sha256=reference['manifest_sha256'],stack=stack,parsed=count,
             branch_order=list(BRANCHES),summary=summarize(rows),rows=rows)
    save(work/'reset.json',doc)
    print(doc['summary'])
    return 0 if doc['summary']['accepted']==20 else 2


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path,help='new private directory')
    raise SystemExit(run(p.parse_args().out.resolve()))
