"""AT08f. A single matched scene is a development check, never a leaderboard."""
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

from bank_audit import HERE, encode, need, sha, receipt_sum
from linux_camera import SCENE, VIEWS, exclusive_device, make_deterministic_env, report as camera_report
from native_reset import configure, observe, passed, save, seed
from reset_census import prior
from vla_diag_atlas_session import Trial, episode, paired_effect, policy_worker, faults, ATOMS

PROTOCOL = 'AT08f-policy-process-smoke-v1'
CAMERA = 'bbc36e1d95d7ba57461af54cdb7fdb2a754de0ab9c97515c67a698d6918d0a09'
ADAPTER = 'be7fa4ac8a4444800791a15b41d3e5d184e3a39673616dbb97cd94bb63b6f97a'
WEIGHT = '9a9f6413e42c0f332fccbce9a0dc796af2790f82cf002f791cdbf7e01e1afca8'
INTERFACE = dict(name='SmolVLA-LIBERO-external',revision=WEIGHT,horizon=10,wrist=True,uses_proprio=True,uses_language=True)
BUDGET = 280


def lock():
    raw=(HERE/'linux_camera.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==CAMERA,'unknown gate')
    doc=json.loads(raw)
    need(camera_report(doc['cpu'],doc['gpu'])==doc and doc['summary']['matched']==5,'incomplete gate')
    return doc


def jobs(init=1):
    ordered = [('ap','clean'),('ap','zero'),('ar','clean'),('bp','clean'),('br','clean')]
    ordered += [('ap',v) for v in ('shoulder','lateral_push','external_patch','wrist_stale','eef_y_stale',
                                  'fingers_stale','paraphrase--ap','correct_target--ap',
                                  'ambiguous_target--ap-or-bp','ambiguous_target--bp-or-ap')]
    return [Trial(SCENE.id,init,g,c) for g,c in ordered]


def key(trial):
    return trial.key(policy=WEIGHT,adapter=ADAPTER,budget=BUDGET,reset_seed=60500)


def handover(t,folder,egl):
    return handover_from(t,folder,egl,lock())


def handover_from(t,folder,egl,proof):
    need(t.scene_id==proof['scene_id'] and proof['summary']['matched']==5,'wrong physical layer')
    m,bddl=t.scene.compile(t.init,t.goal)
    path=folder/'episode.bddl'
    if egl is None:
        need(path.read_bytes()==bddl.encode(),'private input mismatch')
    else:
        with path.open('xb') as f:
            f.write(bddl.encode())
    pin=proof['cpu'][t.init][0]
    seed(m['seed'])
    env=make_deterministic_env(str(path),use_camera=egl is not None,gpu_id=egl if egl is not None else 0)
    try:
        b=observe(env,t.scene,m['seed'])
        need(passed(b) and b['end']==pin['end'] and b['trace']==pin['trace'],'handover is not locked')
        if egl is not None:
            for view in VIEWS:
                shot=env.sim.render(width=256,height=256,camera_name=view)
                need(sha(shot.tobytes())==proof['gpu'][t.init][0]['rgb'][view],'camera mismatch')
        return env
    except Exception:
        env.close()
        raise


def replay(root,k,*,init=1):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','replay must be CPU only')
    t=jobs(init)[k]
    need(init==1 or t.condition=='clean','only clean branches may be extended')
    folder=root/key(t)
    need(not (folder/'replay.json').exists(),'duplicate replay')
    commands=np.load(folder/'actions.npy',allow_pickle=False)
    env=handover(t,folder,None)
    try:
        _,phys,detail,online=episode(env,t,BUDGET,replay=commands)
    finally:
        env.close()
    primary=json.loads((folder/'primary.json').read_bytes())
    need(online is None and encode(phys)==encode(primary['physical']), 'process or command mismatch')
    need(all(encode(v)==encode(primary['private'][k]) for k,v in detail.items()),'per-step mismatch')
    save(folder/'replay.json',dict(key=key(t),physical_sha256=sha(encode(phys))))


def run_one(root,k,client,egl,*,init=1):
    t=jobs(init)[k]
    need(init==1 or t.condition=='clean','only clean branches may be extended')
    folder=root/key(t)
    folder.mkdir(exist_ok=False)
    save(folder/'lock.json',dict(key=key(t),slot=k,protocol=PROTOCOL))
    env=handover(t,folder,egl)
    try:
        actions,physical,detail,online=episode(env,t,BUDGET,client=client)
    finally:
        env.close()
        del env
        gc.collect()
    with (folder/'actions.npy').open('xb') as f:
        np.save(f,actions,allow_pickle=False)
    save(folder/'primary.json',dict(physical=physical,private=detail,online=online))
    cp=dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for name in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','SMOLVLA_LIBERO'):
        cp.pop(name,None)
    subprocess.run([sys.executable,str(Path(__file__).resolve()),'--replay',str(root),'--slot',str(k),'--init',str(init)],
                   check=True,timeout=140,env=cp)
    playback=json.loads((folder/'replay.json').read_bytes())
    need(playback==dict(key=key(t),physical_sha256=sha(encode(physical))),'replay receipt')
    effect=None
    if t.condition in (*faults.PHYSICS,*faults.CHANNEL):
        ref=root/key(jobs()[0])
        ref_data=json.loads((ref/'primary.json').read_bytes())['private']
        effect=paired_effect(t.condition,ref_data,detail,np.load(ref/'actions.npy',allow_pickle=False),actions)
    ms=online.pop('worker_ms')
    need(len(ms)==28 and all(math.isfinite(x) and x>=0 for x in ms),'worker time')
    online['worker_ms_p50_p95']=np.percentile(ms,[50,95]).tolist()
    row=dict(key=key(t),goal=None if t.language and t.language.ambiguous else t.goal,condition=t.condition,
             physical=physical,online=online,replay=playback['physical_sha256'],effect=effect)
    check(t,row)
    save(folder/'receipt.json',row)
    print('VERIFIED',k,t.condition,flush=True)
    return row


def check(t,r):
    ambiguous=bool(t.language and t.language.ambiguous)
    need(set(r)=={'key','goal','condition','physical','online','replay','effect'} and r['key']==key(t)
         and r['condition']==t.condition and r['goal']==(None if ambiguous else t.goal),'unexpected request')
    p,o=r['physical'],r['online']
    need(set(p)=={'process','endpoint','pretrigger','commands_sha256','states_sha256','end','actuation'}
         and sha(encode(p))==r['replay'],'missing replay')
    need(set(o)=={'clock','query_ticks','changed_queries','changed_frames','worker_ms_p50_p95'}
         and o['query_ticks']==list(range(1,281,10)),'replan frequency')
    full=o['clock']['full']
    need(full['ticks']==280 and abs(full['sim_s']-14)<1e-6 and full['complete_calls']==28 and
         0<full['blocked_s']<=full['wall_s'] and full['blocked_s']==full['request_union_s']==full['request_sum_s']
         and abs(full['wall_minus_sim_s']-(full['wall_s']-full['sim_s']))<1e-9,'bad clock')
    need(o['changed_queries'] in ([],[11]) and set(o['changed_queries'])<=set(o['changed_frames'])<=set(range(11,17))
         and (t.condition in faults.CHANNEL or not o['changed_frames']), 'unexpected sensor change')
    if ambiguous:
        need(p['process'] is None and p['pretrigger'] is None and o['clock']['first_strict'] is None
             and p['endpoint']['language']['determinate_goal_met'] is None,'arbitrary ambiguity label')
    else:
        proc=p['process']
        need(proc['quality'] is not None and proc['terminal']['horizon']==280 and
             proc['terminal']['goal_maintained']==p['endpoint']['predicates'][t.goal],'no process result')
        need((proc['terminal']['strict_first'] is None)==(o['clock']['first_strict'] is None),'completion clock')
    if t.condition in faults.PHYSICS:
        triggers={'lateral_push':[11],'shoulder':list(range(11,17)),'zero':[]}[t.condition]
        need(p['actuation']['mode']==t.condition and p['actuation']['triggers']==triggers
             and p['actuation']['ticks']==280 and p['actuation']['substeps']==25,'trigger drift')
    else:
        need(p['actuation'] is None,'unrequested physical hook')


def report(rows):
    trials=jobs()
    for t,r in zip(trials,rows,strict=True):
        check(t,r)
    need(rows[1]['effect']=={'identity':True} and all(rows[0]['physical'][k]==rows[1]['physical'][k]
         for k in rows[0]['physical'] if k!='actuation'),'non-identical zero')
    result={}
    for label,indices in dict(clean=[0,2,3,4],physics=[5,6],sensors=[7,8,9,10],language=[11,12]).items():
        scores=[rows[k]['physical']['process'] for k in indices]
        result[label]=dict(n=len(scores),strict=sum(s['terminal']['strict'] for s in scores),
            tolerant=sum(s['quality']['tolerant'] for s in scores),first_pass=sum(s['quality']['first_pass'] for s in scores),
            followed=sum(s['terminal']['followed'] for s in scores),
            strict20=sum(s['terminal']['strict20'] is True for s in scores),
            supported=sum(rows[k]['physical']['endpoint']['supported'][trials[k].goal] for k in indices))
    full=[r['online']['clock']['full'] for r in rows]
    summary=dict(shared_starts=1,policy_episodes=len(rows),zero_controls=1,ambiguous=2,
        compatible=sum(r['physical']['endpoint']['language']['compatible'] for r in rows[-2:]),
        delivered_sensor_changes=sum(bool(r['online']['changed_queries']) for r in rows),
        independent_cpu_replays=len(rows),policy_queries=sum(f['complete_calls'] for f in full),
        full_seconds={k:receipt_sum(f[k] for f in full) for k in ('wall_s','sim_s','blocked_s','wall_minus_sim_s')},
        outcomes=result)
    return dict(protocol=PROTOCOL,camera_sha256=CAMERA,policy=INTERFACE,adapter_sha256=ADAPTER,
                start=SCENE.start(1)['start_id'],summary=summary,rows=rows)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--run',type=Path)
    g.add_argument('--replay',type=Path,help=argparse.SUPPRESS)
    g.add_argument('--verify',type=Path)
    ap.add_argument('--slot',type=int,choices=range(15))
    ap.add_argument('--init',type=int,choices=range(5),default=1,help=argparse.SUPPRESS)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies',type=Path)
    a=ap.parse_args()
    lock()
    if a.verify:
        data=a.verify.read_bytes().replace(b'\r\n',b'\n')
        doc=report(json.loads(data)['rows'])
        need(encode(doc)+b'\n'==data,'report drift')
        print(sha(data),doc['summary'])
    elif a.replay:
        replay(a.replay,a.slot,init=a.init)
    else:
        root=a.run.resolve()
        root.mkdir(parents=True,exist_ok=False)
        need(configure(root)==prior()['stack'],'simulator stack')
        roster=[key(t) for t in jobs()]
        need(len(roster)==len(set(roster))==15,'duplicate requests')
        save(root/'plan.json',roster)
        path=HERE.parent/'codex-030-benchmark-execution'/'smolvla_external.py'
        need(sha(path.read_bytes())==ADAPTER, 'adapter changed')
        rows=[]
        with exclusive_device(a.gpu) as egl,policy_worker(path,a.worker_python,a.dependencies) as client:
            need(client.info['interface']==INTERFACE,'policy contract')
            client.smoke_check()
            print('WARMUP VERIFIED',flush=True)
            for k in range(len(roster)):
                rows.append(run_one(root,k,client,egl))
                if k==1:
                    need(rows[1]['effect']['identity'],'zero gate')
        doc=report(rows)
        save(root/'policy_smoke.json',doc)
        print(doc['summary'])


if __name__=='__main__':
    main()
