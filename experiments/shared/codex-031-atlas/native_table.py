"""AT08s: known native physical layer, twenty clean trials and an excluded zero gate."""
from __future__ import annotations

import argparse
import gc
import json
import math
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from bank_audit import HERE, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import policy_smoke as sim
import tbd_gate as gate
import vla_diag_atlas_breadth as breadth

PROTOCOL='AT08s-native-table-clean-v1'
LAYER='atlas-native-08p'
CAMERA='09c1f00f000e49af604c4bcfab6e7c9a1603782f065e5b263f129243135d6737'
CPU='e63e6e2800da4a4bccd7d9fb0a31c8490ce90286b797d5e55d9efc261809e7c9'
GATE='81a93f7c5387994b28287f7274ddeebfb19d1f62fbd4f44918176096b1919c0d'
TICKS=280
SCHEDULE='a0b5454631d597bd46ea5b3b58629cdcb2d5603edf3a1a7587cc484adef23c42'
IDENTITY='3008224f09945f9d29db4c16606db3258174b0ad439b3edfff0a0e9d7c28b94e'
SNAPSHOT='7df47bd1d597254a67edea96a6f21bc53d11ccc687cc598d201b41205321e033'
JOBS=tuple(sim.Trial(sim.SCENE.id,i,g,c) for i in (1,0,2,3,4) for g in ('ap','ar','bp','br')
           for c in (('clean','zero') if (i,g)==(1,'ap') else ('clean',)))


def pinned(file,digest):
    raw=(HERE/file).read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==digest,'source drift: '+file)
    return json.loads(raw)


def camera():
    doc=pinned('native_camera.json',CAMERA)
    need(doc['cpu']==pinned('native_cpu.json',CPU) and sim.camera_report(doc['cpu'],doc['gpu'])==doc
         and doc['summary']['matched']==5,'platform drift')
    return doc


def schedule():
    proof=camera()
    receipt=pinned('tbd_native_gate.json',GATE)
    need(gate.report(receipt['rows'],gate.NATIVE)==receipt,'policy drift')
    identity=dict(policy=receipt['interface']['revision'],adapter=receipt['adapter'],reset_seed=receipt['seed'])
    keys=[t.key(**identity,budget=TICKS) for t in JOBS]
    items=[breadth.item(t.scene_id,t.init,t.goal,proof['cpu'][t.init][0]['end']) for t in JOBS if t.condition=='clean']
    plan=dict(schema=breadth.VERSION,layer=LAYER,budget=TICKS,items=items)
    pin=breadth.digest(plan)
    need(len(set(keys))==len(JOBS)==21 and len(breadth.index(plan,pin))==20,'incomplete or duplicated panel')
    return dict(protocol=PROTOCOL,camera=CAMERA,gate=GATE,plan=plan,plan_sha256=pin,identity=identity,
                horizon=receipt['interface']['horizon'],keys=keys)


def locked():
    spec=schedule()
    need((HERE/'native_schedule.json').read_bytes().replace(b'\r\n',b'\n')==encode(spec)+b'\n','dispatch drift')
    need(sha(encode(spec)+b'\n')==SCHEDULE and breadth.digest(spec['identity'])==IDENTITY,'wrong dispatch identity')
    return spec


def clock(o,horizon):
    ticks=list(range(1,TICKS+1,horizon))
    need(set(o)=={'clock','query_ticks','changed_queries','changed_frames','worker_ms_p50_p95'} and
         o['query_ticks']==ticks and o['changed_queries']==o['changed_frames']==[],'unexpected policy clock')
    a,b=o['worker_ms_p50_p95']
    need(all(type(v) is float and math.isfinite(v) for v in (a,b)) and 0<=a<=b,'bad latency')
    span=o['clock']['full']
    breadth.times(span,TICKS)
    need(span['complete_calls']==len(ticks) and 0<span['blocked_s']==span['request_union_s']==span['request_sum_s'],
         'lost or overlapping lockstep inference')


def zero(rows):
    a,b=rows[:2]
    need((a['condition'],b['condition'])==('clean','zero') and a['goal']==b['goal']=='ap','bad zero pair')
    x,y=a['physical'],b['physical']
    need(b['effect']=={'identity':True} and x['actuation'] is None and y['actuation']['mode']=='zero' and
         y['actuation']['triggers']==[] and y['actuation']['ticks']==TICKS and y['actuation']['substeps']==25
         and dict(y,actuation=None)==x,'non-identical zero control')


def report(rows):
    spec=locked()
    need(len(rows)==len(JOBS),'missing rows')
    zero(rows)
    accepted=[]
    for t,key,row in zip(JOBS,spec['keys'],rows,strict=True):
        need(set(row)=={'key','goal','condition','physical','online','replay','effect'} and row['key']==key
             and (row['condition'],row['goal'])==(t.condition,t.goal) and sha(encode(row['physical']))==row['replay'],
             'receipt mismatch')
        clock(row['online'],spec['horizon'])
        if t.condition=='clean':
            m=spec['plan']['items'][len(accepted)]
            accepted.append(dict(request_id=m['request_id'],handover=m['handover'],result=row))
    data=dict(plan_sha256=spec['plan_sha256'],identity=spec['identity'],rows=accepted)
    card=breadth.score(spec['plan'],spec['plan_sha256'],data,revision_identity_sha256=IDENTITY)
    need(card['complete'],'incomplete panel')
    terms=[item['result']['physical']['process']['terminal'] for item in accepted]
    funnel=dict(touch=sum(t['touch_first'] is not None for t in terms),grasp=sum(t['grasp_first'] is not None for t in terms),
                ever_strict=sum(t['strict_first'] is not None for t in terms),strict=sum(t['strict'] for t in terms))
    return dict(protocol=PROTOCOL,schedule=sha(encode(spec)),rows=rows,card=card,funnel=funnel)


def recover(raw):
    need(len(raw)==53851 and sha(raw)==SNAPSHOT,'unregistered 21-row snapshot')
    rows=[json.loads(line) for line in raw.splitlines()]
    need(b''.join(encode(r)+b'\n' for r in rows)==raw,'noncanonical source')
    return dict(**report(rows),snapshot=SNAPSHOT)


def replay(root,k):
    need(os.environ['CUDA_VISIBLE_DEVICES']=='' and 0<=k<len(JOBS),'replay on CPU only')
    key=locked()['keys'][k]
    folder=root/key
    save(folder/'replay.lock',key)
    actions=np.load(folder/'actions.npy',allow_pickle=False)
    t=JOBS[k]
    env=sim.handover_from(t,folder,None,camera())
    try:
        _,physical,detail,online=sim.episode(env,t,TICKS,replay=actions)
    finally:env.close()
    primary=json.loads((folder/'primary.json').read_bytes())
    need(online is None and encode(physical)==encode(primary['physical']) and
         all(encode(v)==encode(primary['private'][name]) for name,v in detail.items()),'replay divergence')
    save(folder/'replay.json',dict(key=key,digest=sha(encode(physical))))


def run_one(root,spec,k,client,egl):
    t,key=JOBS[k],spec['keys'][k]
    folder=root/key
    folder.mkdir()
    save(folder/'lock.json',dict(slot=k,key=key))
    env=sim.handover_from(t,folder,egl,camera())
    try:actions,physical,detail,online=sim.episode(env,t,TICKS,client=client)
    finally:
        env.close()
        del env
        gc.collect()
    with (folder/'actions.npy').open('xb') as f:np.save(f,actions,allow_pickle=False)
    save(folder/'primary.json',dict(physical=physical,private=detail,online=online))
    cp=dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for name in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE'):
        cp.pop(name,None)
    subprocess.run([sys.executable,str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(k)],
                   check=True,timeout=180,env=cp)
    digest=sha(encode(physical))
    need(json.loads((folder/'replay.json').read_bytes())==dict(key=key,digest=digest),'replay receipt')
    effect=None
    if t.condition=='zero':
        anchor=root/spec['keys'][0]
        source=json.loads((anchor/'primary.json').read_bytes())['private']
        effect=sim.paired_effect('zero',source,detail,np.load(anchor/'actions.npy',allow_pickle=False),actions)
    ms=online.pop('worker_ms')
    need(len(ms)==len(online['query_ticks']) and all(math.isfinite(x) and x>=0 for x in ms),'worker time')
    online['worker_ms_p50_p95']=np.percentile(ms,[50,95]).tolist()
    clock(online,spec['horizon'])
    row=dict(key=key,goal=t.goal,condition=t.condition,physical=physical,online=online,replay=digest,effect=effect)
    save(folder/'receipt.json',row)
    print('VERIFIED',k,t.init,t.goal,t.condition,flush=True)
    return row


def run(args):
    root=args.run.resolve()
    spec=locked()
    root.mkdir(parents=True)
    save(root/'plan.json',spec)
    need(configure(root)==prior()['stack'],'simulator mismatch')
    path=gate.NATIVE.entry
    rows=[]
    with sim.exclusive_device(args.gpu) as egl,sim.policy_worker(path,args.worker_python,args.dependencies) as client:
        gate.handshake(client.info,path.read_bytes(),gate.NATIVE)
        client.smoke_check()
        print('WARMUP VERIFIED',flush=True)
        for k in range(len(JOBS)):
            rows.append(run_one(root,spec,k,client,egl))
            if k==1:zero(rows)
    doc=report(rows)
    save(root/'native_table.json',doc)
    print(doc['funnel'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    for k in ('freeze','verify','run','replay','recover'):mode.add_argument('--'+k,type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--slot',type=int)
    parser.add_argument('--gpu',type=int)
    parser.add_argument('--worker-python',type=Path)
    parser.add_argument('--dependencies')
    args=parser.parse_args()
    if args.freeze:save(args.freeze,schedule())
    elif args.replay:replay(args.replay,args.slot)
    elif args.recover:
        save(args.out,recover(args.recover.read_bytes()))
    elif args.verify:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        got=json.loads(raw)
        doc=recover(b''.join(encode(r)+b'\n' for r in got['rows']))
        need(encode(doc)+b'\n'==raw,'changed report')
        print(sha(raw),doc['funnel'],doc['card']['scores']['full'])
    else:run(args)
