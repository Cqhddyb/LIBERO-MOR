"""AT02c. Calibration by controlled placement only; no inference or robot competence claims."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import traceback

import numpy as np

from bank_audit import HERE, bank, encode, need, sha
from native_reset import BRANCHES, ROOT, NEUTRAL, configure, engine, observe, pairs, save
from reset_census import PRIOR, prior
from vla_diag_atlas_metrics import TransferRecorder
from auditable_verifier import free_joint_qpos_address

VERSION='AT02c-transfer-predicate-controls-v1'
METER='b97e190e1f02f02e42bbd01c46bf283e0cae2bf0e4d21edaab111de86bb966d0'
ATOMS=('ap','ar','bp','br')


def controls():
    need(sha((ROOT/'scripts/vla_diag_atlas_metrics.py').read_bytes().replace(b'\r\n',b'\n'))==METER,'AT06a changed')
    base=prior()
    return [(scene,i,branch,row['branches'][j]['end'])
            for (scene,i),row in zip(pairs(),base['rows'],strict=True) for j,branch in enumerate(BRANCHES)]


def release(env,scene,g):
    model=env.sim.model._model
    data=env.sim.data._data
    for target,receiver in scene.assignments(g):
        address,_=free_joint_qpos_address(model,target+'_1')
        joint=model.joint(target+'_1_joint0').id
        speed=model.jnt_dofadr[joint]
        if receiver=='plate':
            xy=data.xpos[env.env.obj_body_id['plate_1'],:2]
        else:
            xy=data.site_xpos[model.site(receiver+'_1_contain_region').id,:2]
        data.qpos[address:address+2]=xy
        data.qpos[address+2]+=.12
        data.qvel[speed:speed+6]=0.
    env.sim.forward()


def endpoint(env,rec,scene):
    # Read actual colliding geoms, not virtual site.check_contact().
    body=rec.monitor.body_to_instance
    touching={frozenset((body.get(int(rec.m.geom_bodyid[a])),body.get(int(rec.m.geom_bodyid[b]))))
              for a,b in rec.d.contact.geom[:rec.d.ncon]}
    result=[]
    for atom in ATOMS:
        pred=scene.detail(atom)['predicates'][0]
        matches=bool(env.env._eval_predicate(pred))
        direct=frozenset((pred[1],pred[2].removesuffix('_contain_region'))) in touching
        result.append(int(matches)+2*int(direct))
    return result


def branch(env,scene,g):
    rec=TransferRecorder(env,scene.id,g,40)
    frames=[]
    for tick in range(1,41):
        env.env.step(np.array(NEUTRAL))
        rec.tick(NEUTRAL[-1])
        need(not rec.d.warning.number.any() and np.isfinite(env.get_sim_state()).all(),'physics warning')
        if tick>30:
            frames.append(endpoint(env,rec,scene))
    result=rec.finish()
    data=result['clock']['full']
    need(result['quality'] is not None and not result['quality']['first_pass'], 'missing motion or spontaneous pickup')
    return dict(window=[''.join(map(str,col)) for col in zip(*frames,strict=True)],
                goal=result['terminal']['goal_maintained'],strict=result['terminal']['strict'],
                tolerant=result['quality']['tolerant'],sim_s=data['sim_s'],wall_s=data['wall_s'],
                blocked_s=data['blocked_s'],calls=data['complete_calls'],
                end_sha256=sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))


def counts(rows, schedule):
    need(len(rows)==len(schedule),'incomplete')
    total=Counter(); receivers={k:Counter() for k in ('basket','wooden_tray','plate')}
    for r,(scene,i,g,pin) in zip(rows,schedule,strict=True):
        request=scene.compile(i,g)[0]['request_id']
        need(r['request_id']==request and r['handover']==pin,'wrong request or reset')
        if 'exception' in r:
            need(set(r)=={'request_id','handover','exception'} and r['exception'].isidentifier(), 'exception schema')
            total['exceptions']+=1
            continue
        need(set(r)=={'request_id','handover','window','goal','strict','tolerant','sim_s','wall_s',
                     'blocked_s','calls','end_sha256'},'unknown field')
        need(len(r['window'])==4 and all(len(x)==10 and set(x)<=set('0123') for x in r['window']),'terminal frames')
        need(abs(r['sim_s']-2.)<1e-6 and math.isfinite(r['wall_s']) and r['wall_s']>0 and
             r['calls']==r['blocked_s']==0,'sim or wait clock')
        need(len(r['end_sha256'])==64 and all(c in '0123456789abcdef' for c in r['end_sha256']), 'invalid hash')
        need(all(type(r[k]) is bool for k in ('goal','strict','tolerant')),'terminal types')
        intended=set(g.split('-'))
        goal=True; both=True
        for atom,col in zip(ATOMS,r['window'],strict=True):
            native=all(c in '13' for c in col)
            supported=all(c=='3' for c in col)
            if atom in intended:
                receiver=scene.assignments(atom)[0][1]
                info=dict(n=1,region_or_on=int(native),supported=int(supported),
                          native_without_sustained_contact=int(native and not supported))
                receivers[receiver].update(info)
                total.update(info)
                goal &= native
                both &= supported
            else:
                total.update(negative_n=1,cross_goal=int(native),cross_supported=int(supported))
        need(goal==r['goal'] and (goal or not (r['strict'] or r['tolerant'])), 'outcome disagreement')
        total.update(completed_controls=1,both_goals=int(goal),both_supported=int(both))
    return dict(registered_controls=len(schedule),totals=dict(total),by_receiver={k:dict(v) for k,v in receivers.items()},
                policy_runs=0, scope='Evaluator-only placement. A positive result is not a successful robot trajectory.')


def run(work):
    work.mkdir(parents=True,exist_ok=False)
    need(configure(work)==prior()['stack'],'wrong stack')
    jobs=controls(); rows=[]
    path=work/'control.bddl'
    for index,(scene,i,g,pin) in enumerate(jobs):
        m,text=scene.compile(i,g)
        path.write_bytes(text.encode())
        env=None
        row=dict(request_id=m['request_id'],handover=pin)
        released=False
        try:
            env=engine(path,m['seed'])
            status=observe(env,scene,m['seed'])
            need(status['end']==pin,'unmatched handover')
            if index==0:
                TransferRecorder(env,scene.id,g,40)  # validate robot contact coverage before first injection
            release(env,scene,g)
            released=True
            row.update(branch(env,scene,g))
        except Exception as exc:
            (work/f'{index}.error').write_text(traceback.format_exc(),encoding='utf8')
            row['exception']=type(exc).__name__
            if index==0 and not released:
                save(work/'preflight_error.json',row)
                raise
        finally:
            if env is not None:
                env.close()
        rows.append(row)
        save(work/f'branch{index:02d}.json',row)
        if len(rows)%4==0:
            print('RECORDED',len(rows),flush=True)
    doc=dict(protocol=VERSION,prior_sha256=PRIOR,meter_sha256=METER,rows=rows,summary=counts(rows,jobs))
    save(work/'controls.json',doc)
    print(doc['summary'])
    return 2 if doc['summary']['totals'].get('exceptions') else 0


def verify(path):
    raw=path.read_bytes().replace(b'\r\n',b'\n')
    doc=json.loads(raw)
    need(encode(dict(protocol=VERSION,prior_sha256=PRIOR,meter_sha256=METER,rows=doc['rows'],
                    summary=counts(doc['rows'],controls())))+b'\n'==raw,'summary mismatch')
    print(sha(raw),doc['summary'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out',type=Path)
    mode.add_argument('--verify',type=Path)
    args=p.parse_args()
    if args.verify:
        verify(args.verify)
    else:
        raise SystemExit(run(args.out.resolve()))
