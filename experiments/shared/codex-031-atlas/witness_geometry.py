"""AT02e: bind cross-arena transfer candidates to screened CPU handovers. Evaluator only."""
from __future__ import annotations

import argparse
from itertools import product
import json
import os
from pathlib import Path

import numpy as np

from bank_audit import HERE, bank, encode, need, sha
import jaw_controls as jaw
from native_reset import configure, engine, observe, passed, save
import sightlines

SCREEN = '11df41c2eb6cf99d16225da8e29eeaa61a6c4bc6cbd6579fce5fabf9f63da41d'
PROTOCOL = 'AT02e-robot-witness-pilot-v1'
SIGNS = np.array(list(product((-1., 1.), repeat=3)))


def roster():
    raw = (HERE/'sightlines.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha(raw) == SCREEN, 'screen receipt drift')
    doc = json.loads(raw)
    stack, original = sightlines.roster()
    need(encode(sightlines.report(doc['rows'],original))+b'\n' == raw, 'sightline mismatch')
    jobs = []
    for scene in bank.SCENES.values():
        i = min(doc['summary']['screened_indices'][scene.id])
        ident = scene.start(i)['start_id']
        record, = [r for r in doc['rows'] if r['start_id'] == ident]
        jobs.append(dict(scene=scene.id, init=i, trace=record['trace'], end=record['end']))
    need(len(jobs) == len({j['scene'] for j in jobs}) == 180, 'graph count')
    return stack, jobs


def pilot(job):
    scene = bank.SCENES[job['scene']]
    a, b = [bank.TARGETS.index(k) for k in (scene.a,scene.b)]
    return not a%2 and b == a+1


def open_scene(job, folder, goal):
    scene = bank.SCENES[job['scene']]
    meta, text = scene.compile(job['init'],goal)
    path = folder/'task.bddl'
    if not path.exists():
        with path.open('xb') as stream:
            stream.write(text.encode())
    need(path.read_bytes() == text.encode(), 'changed task')
    env = engine(path,meta['seed'])
    try:
        evidence = observe(env,scene,meta['seed'])
        need(passed(evidence) and all(evidence[k] == job[k] for k in ('trace','end')), 'reset drift')
        return env
    except BaseException:
        env.close()
        raise


def boxes(model, data, body):
    """World-space corners of collision primitives; no assumption that object origin is its centre."""
    import mujoco as mj
    ids = np.flatnonzero((model.geom_bodyid == body) & ((model.geom_contype != 0) | (model.geom_conaffinity != 0)))
    need(len(ids)>0, 'no collision geometry')
    types = [int(model.geom_type[i]) for i in ids]
    cloud = []
    for i in ids:
        # MuJoCo provides a local bounding box for each primitive, including meshes.
        aabb = model.geom_aabb[i]
        xyz = aabb[:3] + SIGNS*aabb[3:]
        cloud.append(xyz @ data.geom_xmat[i].reshape(3,3).T + data.geom_xpos[i])
    return np.array(cloud), sorted({mj.mjtGeom(t).name for t in types})


def bounds(points):
    a = np.asarray(points).reshape(-1,3)
    need(len(a) and np.isfinite(a).all(), 'invalid points')
    lo, hi = np.min(a,0), np.max(a,0)
    need(np.all(hi>lo), 'flat object')
    return (lo+hi)*.5, hi-lo


def describe(env, scene):
    e, m, d = env.env, env.sim.model._model, env.sim.data._data
    result = {}
    for obj in scene.objects[:4]:
        body = e.obj_body_id[bank.inst(obj)]
        cloud, types = boxes(m,d,body)
        c, dims = bounds(cloud)
        ids = d.contact.geom[:d.ncon]
        result[obj] = dict(n=len(cloud), kind=types, mm=np.round(1000*dims,2).tolist(),
                           offset_mm=np.round(1000*(c-d.xpos[body]),2).tolist(),
                           rotation=np.round(d.xmat[body].reshape(3,3),3).tolist(),
                           support_contacts=int(np.count_nonzero(np.any(m.geom_bodyid[ids]==body,axis=1))),
                           bottom_mm=round(float(1000*(c[2]-.5*dims[2]-e.workspace_offset[2])),2))
    robot = e.robots[0]
    pads = [m.geom(robot.gripper.naming_prefix+f'finger{i}_pad_collision').id for i in (1,2)]
    hand = m.body(robot.robot_model.eef_name).id
    axis = d.xmat[hand].reshape(3,3).T @ (d.geom_xpos[pads[0]]-d.geom_xpos[pads[1]])
    need(abs(axis[1])>.05 and np.max(np.abs(axis[[0,2]]))<1e-5, 'gripper frame')
    delta = d.xmat[hand].reshape(3,3).T @ (np.mean(d.geom_xpos[pads],axis=0)-d.site_xpos[robot.eef_site_id])
    return dict(objects=result, pad_in_wrist_mm=np.round(1000*delta,2).tolist(),
                separation_mm=round(float(abs(axis[1])*1000),2))


def run(root):
    stack, jobs = roster()
    root.mkdir(parents=True)
    need(configure(root) == stack, 'simulator stack')
    jaw.verify_robot()
    selected = [j for j in jobs if pilot(j)]
    need(len(selected) == 20, 'pilot count')
    save(root/'plan.json',selected)
    rows = []
    for index, job in enumerate(selected):
        folder = root/str(index)
        folder.mkdir()
        env = open_scene(job,folder,'ap-br')
        try:
            details = describe(env,bank.SCENES[job['scene']])
            save(folder/'geometry.json',details)
            rows.append(dict(**job,**details))
            print(index,job['scene'],job['init'],flush=True)
        finally:
            env.close()
    save(root/'geometry.json',dict(protocol=PROTOCOL,screen=SCREEN,rows=rows))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run',type=Path,required=True)
    args = ap.parse_args()
    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    run(args.run.resolve())
