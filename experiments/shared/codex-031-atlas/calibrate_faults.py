"""AT05a: scripted calibration and fresh-process replay, not model evaluation."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
import math
from pathlib import Path
import subprocess
import sys

import numpy as np

from bank_audit import HERE, bank, encode, need, sha
from native_reset import configure, engine, observe, pairs, save
from reset_census import PRIOR, prior
from vla_diag_atlas_faults import PhysicsFault
from vla_diag_atlas_metrics import TransferRecorder

PROTOCOL='AT05a-closed-loop-faults-v1'
MODES=('native','zero','shoulder','lateral_push')


def motions():
    return np.asarray([[.16*s,.12*s,0.,0.,0.,0.,-1.] for s in [1]*20+[-1]*20],dtype='<f8')


def selection(base):
    return [(scene,i,row['branches'][0]['end']) for (scene,i),row in zip(pairs(),base['rows'],strict=True) if i==1]


def execute(env,scene,mode):
    native=env.env
    target=scene.a+'_1'
    rec=TransferRecorder(env,scene.id,'ap-br',40)
    data=env.sim.data._data
    body=native.obj_body_id[target]
    fault=None if mode=='native' else PhysicsFault(native,mode,target)
    jid=int(native.robots[0]._ref_joint_pos_indexes[1])
    qpos=[]; xyz=[]; state=sha256(); prefix=None
    z0=data.xpos[body,2]
    lifted=False
    actions=motions()
    for t,cmd in enumerate(actions,1):
        with fault.tick(t) if fault is not None else nullcontext():
            native.step(cmd.copy())
        rec.tick(cmd[-1])
        actual=np.asarray(env.get_sim_state(),dtype='<f8')
        need(np.isfinite(actual).all() and not data.warning.number.any(),'unstable state')
        state.update(actual.tobytes())
        qpos.append(float(data.qpos[jid]))
        xyz.append(data.xpos[body].tolist())
        if t<=10:
            lifted |= bool(data.xpos[body,2]-z0>=.03)
        if t==10:
            prefix=state.hexdigest()
    quality=rec.finish()
    need(quality['clock']['full']['complete_calls']==0,'unexpected inference')
    touched=any(target in touched for touched in rec.robot_touch[:10])
    grasped=any(t<=10 for t in quality['stable_grips'][target])
    return dict(mode=mode,commands=sha(actions.tobytes()),prefix=prefix,trace=state.hexdigest(),
                before=dict(arm_contact=touched,grasped=grasped,lift_30mm=lifted),
                stats=fault.stats() if fault is not None else None,
                joint2_rad=qpos,target_xyz=xyz)


def collect(work,replay):
    base=prior()
    work.mkdir(parents=True,exist_ok=False)
    need(configure(work)==base['stack'],'different runtime')
    path=work/'transfer.bddl'
    for scene,i,end in selection(base):
        m,text=scene.compile(i,'ap-br')
        path.write_bytes(text.encode())
        for mode in MODES[2:] if replay else MODES:
            env=engine(path,m['seed'])
            try:
                need(observe(env,scene,m['seed'])['end']==end,'unmatched initial state')
                row=execute(env,scene,mode)
                save(work/f'{scene.arena}-{mode}.json',dict(request=m['request_id'],handover=end,**row))
                print('RECORDED',work.name,scene.arena,mode,flush=True)
            finally:
                env.close()


def join(work):
    public=[]
    for scene,i,end in selection(prior()):
        rid=scene.compile(i,'ap-br')[0]['request_id']
        for mode in MODES:
            file=f'{scene.arena}-{mode}.json'
            raw=(work/'primary'/file).read_bytes()
            r=json.loads(raw)
            need(r['request']==rid and r['mode']==mode and r['handover']==end,'wrong enrollment')
            if mode in MODES[2:]:
                need(raw==(work/'replay'/file).read_bytes(),'independent process mismatch')
            joint=np.array(r.pop('joint2_rad')); pos=np.array(r.pop('target_xyz'))
            need(joint.shape==(40,) and pos.shape==(40,3),'wrong sample count')
            if mode=='native':
                orig=joint,pos
            joint_change=np.abs(joint-orig[0]); displ=1000*np.linalg.norm(pos-orig[1],axis=-1)
            need(not joint_change[:10].any() and not displ[:10].any(),'pre-trigger change')
            r.update(max_j2_rad=float(joint_change.max()),max_displacement_mm=float(displ.max()),
                     independent_replay_sha256=sha(raw) if mode in MODES[2:] else None)
            public.append(r)
    return dict(protocol=PROTOCOL,prior_sha256=PRIOR,rows=public,summary=summarize(public))


def summarize(rows):
    inputs=selection(prior())
    need(len(rows)==len(inputs)*4==16,'wrong number of episodes')
    j2=push=replays=zero=0
    for k,(scene,i,end) in enumerate(inputs):
        q=rows[4*k:4*k+4]
        for mode,r in zip(MODES,q,strict=True):
            need(set(r)=={'mode','request','handover','commands','prefix','trace','before','stats','max_j2_rad',
                 'max_displacement_mm','independent_replay_sha256'},'unexpected fields')
            need(r['mode']==mode and r['request']==scene.compile(i,'ap-br')[0]['request_id'] and
                 r['handover']==end and r['commands']==sha(motions().tobytes()), 'input drift')
            need(r['prefix']==q[0]['prefix'] and r['before']==q[0]['before'] and len(r['trace'])==64,'prefix')
            need(all(type(r[v]) is float and math.isfinite(r[v]) and r[v]>=0 for v in ('max_j2_rad','max_displacement_mm')), 'effects')
            if mode in MODES[:2]:
                need(r['trace']==q[0]['trace'] and r['max_j2_rad']==r['max_displacement_mm']==0 and
                     r['independent_replay_sha256'] is None, 'zero condition drift')
                zero+=int(mode=='zero')
            else:
                need(len(r['independent_replay_sha256'])==64,'missing independent replay')
                replays+=1
            s=r['stats']
            if mode=='native':
                need(s is None,'hook on reference')
                continue
            triggers={'zero':[],'lateral_push':[11],'shoulder':list(range(11,17))}[mode]
            need(s['ticks']==40 and s['mode']==mode and s['triggers']==triggers and s['substeps']>0,'trigger')
            need(s['J2_modulations']==s['substeps']*(6 if mode=='shoulder' else 0) and
                 s['push_substeps']==s['substeps']*(mode=='lateral_push'), 'nonlocal effect')
            if mode=='shoulder':
                need(s['max_abs_torque_delta_Nm']>0 and math.isclose(s['max_abs_sent_Nm'],.8*s['max_abs_requested_Nm'])
                     and math.isclose(s['max_abs_torque_delta_Nm'],.2*s['max_abs_requested_Nm']),'wrong reduction')
                j2+=int(r['max_j2_rad']>=.001)
            if mode=='lateral_push':
                need(s['body_mass_kg']>0 and math.isclose(abs(s['force_y_N']),18*s['body_mass_kg']), 'wrong force')
                push+=int(r['max_displacement_mm']>=10)
    return dict(rooms=4,primary=16,zero_matched=zero,independent_replays=replays,policy_runs=0,
                j2_requested=4,j2_effective=j2,push_requested=4,push_effective=push)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    cmd=parser.add_mutually_exclusive_group(required=True)
    cmd.add_argument('--run',type=Path)
    cmd.add_argument('--verify',type=Path)
    cmd.add_argument('--replay',type=Path,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.verify:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        rows=json.loads(raw)['rows']
        doc=dict(protocol=PROTOCOL,prior_sha256=PRIOR,rows=rows,summary=summarize(rows))
        need(encode(doc)+b'\n'==raw,'receipt changed')
        print(sha(raw),doc['summary'])
    elif args.replay:
        collect(args.replay,True)
    else:
        work=args.run.resolve()
        work.mkdir(parents=True,exist_ok=False)
        collect(work/'primary',False)
        subprocess.run([sys.executable,str(Path(__file__).resolve()),'--replay',str(work/'replay')],check=True)
        doc=join(work)
        save(work/'calibration.json',doc)
        print(doc['summary'])
