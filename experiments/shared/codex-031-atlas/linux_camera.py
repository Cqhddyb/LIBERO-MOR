"""AT08e: first Linux development scene, host-local state, RGB and segmentation checks."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys
import traceback

import numpy as np

from bank_audit import HERE, bank, encode, need, sha
from native_reset import configure, engine, observe, passed, save, seed
from reset_census import prior
from sightlines import flags, observe as geometry
from vla_diag_atlas_device import SHARED, exclusive_device

sys.path.insert(0,str(SHARED/'vla-diag-four-suite-core-probes'))
from auditable_verifier import make_deterministic_env

PROTOCOL = 'AT08e-linux-reset-and-camera-v1'
HOST = '1605ba713dd5e6be2f9ebecd4fbe0ee5723895f60551ce78bf8a5ca25cbf314e'
SCENE = bank.SCENES['main--chocolate_pudding--cream_cheese']
GOALS = ('ap','br')
VIEWS = ('agentview','robot0_eye_in_hand')


def state_pair(i, b):
    need(all(re.fullmatch('[0-9a-f]{64}',b[k]) for k in ('trace','end')), 'bad state hashes')
    return SCENE.id,i,b['trace'],b['end'],passed(b)


def cpu_row(folder,i,goal):
    path = folder/'task.bddl'
    m,bddl = SCENE.compile(i,goal)
    path.write_bytes(bddl.encode())
    env = engine(path,m['seed'])
    try:
        if goal == 'ap':
            return observe(env,SCENE,m['seed'])
        source = json.loads((folder.parent/'ap'/'record.json').read_bytes())
        measure = geometry(env,SCENE,i,source['trace'],source['end'])
        return dict(start_id=m['start_id'],trace=source['trace'],end=source['end'],**measure)
    finally:
        env.close()


def camera_counts(env,scene):
    import mujoco as mj
    mask = env.sim.render(width=256,height=256,camera_name='agentview',segmentation=True)
    need(mask.shape == (256,256,2), 'segmentation shape')
    model = env.sim.model._model
    roots = [env.env.obj_body_id[o+'_1'] for o in scene.objects]
    owner = np.full(model.nbody,-1,dtype=int)
    for bid in range(1,model.nbody):
        owner[bid] = roots.index(bid) if bid in roots else owner[model.body_parentid[bid]]
    geoms = mask[:,:,1][mask[:,:,0]==int(mj.mjtObj.mjOBJ_GEOM)]
    need(len(geoms) and geoms.min()>=0 and geoms.max()<model.ngeom,'invalid segmentation')
    selected = owner[model.geom_bodyid[geoms]]
    return np.bincount(selected[selected>=0],minlength=len(roots)).tolist()


def gpu_row(folder,i,goal,egl):
    p = folder/'task.bddl'
    m,text = SCENE.compile(i,goal)
    p.write_bytes(text.encode())
    seed(m['seed'])
    env = make_deterministic_env(str(p),gpu_id=egl)
    try:
        b = observe(env,SCENE,m['seed'])
        images = {}
        for view in VIEWS:
            rgb = env.sim.render(width=256,height=256,camera_name=view)
            need(rgb.shape==(256,256,3) and rgb.dtype==np.uint8 and np.std(rgb)>1, 'empty or malformed RGB')
            images[view] = sha(rgb.tobytes())
        return dict(trace=b['trace'],end=b['end'],passed=bool(passed(b)),rgb=images,
                    pixels=camera_counts(env,SCENE),samples=int(env.sim.model._model.vis.quality.offsamples))
    finally:
        env.close()


def cpu_check(i,rows):
    from verify_reset import check_fields
    b,g = rows
    check_fields([dict(start_id=SCENE.start(i)['start_id'],branches=[b,b])])
    return flags(g,state_pair(i,b))


def gpu_check(b,rows):
    why = []
    a,c = rows
    for item in (a,c):
        need(set(item)=={'trace','end','passed','rgb','pixels','samples'} and type(item['passed']) is bool,
             'camera fields')
        need(set(item['rgb'])==set(VIEWS) and all(re.fullmatch('[0-9a-f]{64}',x)
             for x in [item['trace'],item['end'],*item['rgb'].values()]), 'image or state digest')
        v = item['pixels']
        need(len(v)==5 and all(type(x) is int and 0<=x for x in v) and sum(v)<=256**2, 'pixel counts')
        if not item['passed'] or any(item[k]!=b[k] for k in ('trace','end')):
            why.append('cpu_mismatch')
        if min(v[:4])<math.ceil(12*256**2/96**2):
            why.append('pixels')
        if item['samples']!=0 or len(set(item['rgb'].values()))!=2:
            why.append('camera_setup')
    if a['rgb']!=c['rgb'] or a['pixels']!=c['pixels']:
        why.append('image_mismatch')
    return sorted(set(why))


def report(cpu,gpu):
    raw = (HERE/'host_parity.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==HOST and len(cpu)==len(gpu)==5,'upstream or roster mismatch')
    r, = [x for x in json.loads(raw)['rows'] if x['request_id']==SCENE.compile(1,'ap-br')[0]['request_id']]
    match = all(cpu[1][0][k]==r[k] for k in ('trace','end'))
    failed = {}
    for i,(a,b) in enumerate(zip(cpu,gpu,strict=True)):
        reasons = cpu_check(i,a)+gpu_check(a[0],b)
        if reasons:
            failed[str(i)]=reasons
    return dict(protocol=PROTOCOL,source_sha256=HOST,scene_id=SCENE.id,goals=list(GOALS),
                cpu=cpu,gpu=gpu,summary=dict(starts=5,cpu_environments=10,egl_environments=10,
                matched=5-len(failed),failures=failed,other_linux_match_s1=match,policy_calls=0))


def record(root,fn,egl=None):
    root.mkdir()
    results=[]
    for i in range(5):
        rows=[]
        for goal in GOALS:
            folder=root/str(i)/goal
            folder.mkdir(parents=True,exist_ok=False)
            try:
                r = fn(folder,i,goal) if egl is None else fn(folder,i,goal,egl)
            except Exception:
                (folder/'failure.txt').write_text(traceback.format_exc(),encoding='utf8')
                raise
            save(folder/'record.json',r)
            rows.append(r)
        results.append(rows)
        print('Measured',i,flush=True)
    save(root/'rows.json',results)
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    group=p.add_mutually_exclusive_group(required=True)
    group.add_argument('--cpu',type=Path)
    group.add_argument('--render',type=Path)
    group.add_argument('--verify',type=Path)
    p.add_argument('--gpu',type=int)
    a=p.parse_args()
    if a.verify:
        raw=a.verify.read_bytes().replace(b'\r\n',b'\n')
        got=json.loads(raw)
        doc=report(got['cpu'],got['gpu'])
        need(encode(doc)+b'\n'==raw,'record mismatch')
        print(sha(raw),doc['summary'])
    elif a.cpu:
        root=a.cpu.resolve()
        root.mkdir(parents=True,exist_ok=False)
        need(configure(root)==prior()['stack'],'different sim versions')
        cpu=record(root/'cpu',cpu_row)
        need(not any(cpu_check(i,r) for i,r in enumerate(cpu)),'CPU environment rejected')
        save(root/'cpu-lock.json',dict(sha256=sha(encode(cpu))))
    else:
        root=a.render.resolve(strict=True)
        cpu=json.loads((root/'cpu'/'rows.json').read_bytes())
        need(len(cpu)==5 and not any(cpu_check(i,r) for i,r in enumerate(cpu)) and
             json.loads((root/'cpu-lock.json').read_bytes())==dict(sha256=sha(encode(cpu))), 'CPU gate')
        import os
        os.environ['LIBERO_CONFIG_PATH']=str(root/'config')
        with exclusive_device(a.gpu) as egl:
            gpu=record(root/'egl',gpu_row,egl)
        doc=report(cpu,gpu)
        save(root/'linux_camera.json',doc)
        print(doc['summary'])
        if doc['summary']['matched']!=5:
            raise SystemExit(2)
