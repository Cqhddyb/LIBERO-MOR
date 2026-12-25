"""AT09c: private sensor fixtures; publish only hashes and verification counts."""
import argparse
import json
from pathlib import Path
import re

import numpy as np

from bank_audit import encode, need, sha
from native_reset import configure, save
from reset_census import prior
import policy_smoke as smoke
import vla_diag_atlas_rgbd as sensor

PROTOCOL='AT09c-calibrated-views-v1'


def capture(root,i):
    import mujoco as mj
    t=smoke.jobs(i)[0]
    folder=root/str(i)
    folder.mkdir()
    with (folder/'episode.bddl').open('xb') as f:
        f.write(t.scene.compile(i,t.goal)[1].encode())
    env=smoke.handover(t,folder,None)
    try:
        pin=smoke.lock()['cpu'][i][0]['end']
        def state(): return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
        need(state()==pin,'incorrect starting state')
        model=env.sim.model._model
        model.vis.quality.offsamples=0
        views={}
        with mj.Renderer(model,height=256,width=256) as renderer:
            for camera in sensor.CAMERAS:
                first=sensor.observe(env,camera,renderer)
                second=sensor.observe(env,camera,renderer)
                need(state()==pin and all(np.array_equal(first[k],second[k]) for k in first),'capture drift')
                views[camera]=sensor.measure(first)
                with (folder/(camera+'.npz')).open('xb') as f: np.savez(f,**first)
        result=dict(init=i,handover=pin,unchanged=state()==pin,repeats=2,views=views)
        save(folder/'receipt.json',result)
        return result
    finally:
        env.close()


def report(rows):
    lock=smoke.lock()
    need(len(rows)==5,'missing views')
    stats=[]
    for i,r in enumerate(rows):
        need(set(r)=={'init','handover','unchanged','repeats','views'} and r['init']==i and
             r['handover']==lock['cpu'][i][0]['end'] and r['unchanged'] is True and r['repeats']==2
             and set(r['views'])==set(sensor.CAMERAS),'bad handover')
        for v in r['views'].values():
            need(set(v)=={'fields','roundtrip_px','valid_depth'} and set(v['fields'])==set(sensor.FIELDS) and
                 all(re.fullmatch('[0-9a-f]{64}',x) for x in v['fields'].values()) and
                 v['valid_depth']==65536 and 0<=v['roundtrip_px']<1e-5,'malformed view')
            stats.append(v['roundtrip_px'])
        a,b=[v['fields'] for v in r['views'].values()]
        need(all(a[key]==b[key] for key in ('eef_xyzw','fingers')) and a['T']!=b['T'],'inconsistent stereo')
    need(len({r['views']['agentview']['fields']['color'] for r in rows})==5,'repeated layout')
    return dict(protocol=PROTOCOL,reset_pin=smoke.CAMERA,rows=rows,
                summary=dict(starts=len(rows),paired_views=len(stats),max_roundtrip_px=max(stats),
                             camera_backend='llvmpipe',policy_calls=0,physical_actions=0))


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--verify',type=Path)
    args=ap.parse_args()
    if args.verify:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        result=report(json.loads(raw)['rows'])
        need(encode(result)+b'\n'==raw,'changed report')
        print(sha(raw),result['summary'])
    else:
        root=args.run.resolve()
        root.mkdir(parents=True)
        need(configure(root)==prior()['stack'],'wrong simulator')
        sensor.software_device()
        result=report([capture(root,i) for i in range(5)])
        save(root/'calibrated_views.json',result)
        print(result['summary'])
