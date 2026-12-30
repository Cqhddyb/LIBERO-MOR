"""Instrument a sealed action replay; do not dispatch a skill, score a model or create new trials."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
import multiprocessing
import os
from pathlib import Path
import sys
import traceback
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-293-rua-split-repair'))
import run293 as parent
from run293 import cpu,need,pin,sha,read,save,encode,original
import vla_diag_rua_receiver_motion as motion

PILOT = 'e85059830bc277602f773d459cfca5f0773b2a3d04431f9fdfa152dc3d2a420e'
PLAN = 'b92c61ef2a1976fc96001f678653f2873973d2f25b1c9be90f79d0d22e365508'
FIRST = 16


@lru_cache(None)
def roster():
    jobs = parent.roster()
    need(pin(jobs)==PLAN and parent.FIRST==2*FIRST,'changed intervention design')
    selected = [dict(index=i,key=t['key'],token=pin([motion.VERSION,PLAN,i,t['key']])) for i,t in enumerate(jobs)
                if t['arm'] in ('reroute_b','both')]
    need([r['index'] for r in selected]==list(range(1,1200,2)) and len({x['token'] for x in selected})==600,
         'wrong instrument order')
    return selected


def order(phase,pilot=None,ledger=None):
    need((phase=='pilot' and pilot is ledger is None) or
         (phase=='rest' and parent.score.valid(pilot) and parent.score.valid(ledger) and ledger!=PILOT),
         'parent or development panel not locked')
    return dict(phase=phase,plan=pin(roster()),pilot=pilot,ledger=ledger or PILOT,
                workers=4 if phase=='pilot' else 16,ids=list(range(FIRST) if phase=='pilot' else range(FIRST,600)))


def checked_source(archive,source,grant):
    prior = parent.order(grant['phase'],None if grant['phase']=='pilot' else PILOT)
    rows = parent.collect(source,prior,archive)
    need(pin(rows)==grant['ledger'],'unmatched source ledger')
    return dict(zip(grant['ids'],rows[1::2],strict=True))


def sample(env,s,t,prefix,tape):
    indexes = [env.env.obj_body_id[name+'_1'] for name in s.objects[:4]]
    step = env.env.step
    seen = []
    tick = 0
    def observed(u):
        nonlocal tick
        answer = step(u)
        tick += 1
        if 280<=tick<=560 or tick==840:
            seen.append(env.sim.data._data.xpos[indexes].copy())
        return answer
    env.env.step = observed
    try:
        data,used,_ = parent.episode(env,s,t,prefix,tape)
    finally:
        env.env.step = step
    xyz = np.asarray(seen,dtype='<f8')
    need(used.tobytes()==tape.tobytes() and xyz.shape==(282,4,3) and tick==840,'monitor or command drift')
    info = {k:motion.reduce_motion(x[:-1].tolist(),x[-1].tolist())
            for k,x in zip(motion.BODIES,xyz.transpose(1,0,2),strict=True)}
    return data,info,sha(xyz.tobytes())


def execute(args):
    root,archive,source,i,row = args
    ticket = roster()[i]
    t,j,src,_,prefix = parent.evidence(archive,ticket['index'])
    config = root/('pilot' if i<FIRST else 'rest')/'config'
    need(pin(t)==pin(row['ticket']) and t['key']==ticket['key'] and
         os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         os.environ.get('LIBERO_CONFIG_PATH')==str(config) and (config/'config.yaml').is_file(),'unsafe replay')
    folder = root/ticket['token']
    folder.mkdir()
    save(folder/'ticket.json',ticket)
    env = None
    try:
        path = source/ticket['key']/'actions.npy'
        need(path.resolve(strict=True)==path,'indirect tape')
        tape = np.load(path,allow_pickle=False)
        need(sha(tape.tobytes())==row['physical']['commands'][-1],'different tape')
        env,scene = original.handover(j,src,True)
        data,info,trace = sample(env,original.vocabulary(scene,j['goal']),t,prefix,tape)
        need(encode(data)==encode(row['physical']) and pin(data)==row['replay'],'instrumented replay drift')
        result = dict(ticket=ticket,positions=trace,record=motion.measure_row(row,info))
        save(folder/'receipt.json',result)
        return result
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as f:
            f.write(traceback.format_exc())
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def collect(root,grant,archive,source):
    src = checked_source(archive,source,grant)
    folder = root/grant['phase']
    need(encode(read(folder/'assigned.json'))==encode(grant)==encode(read(root.parent/(grant['phase']+'.permit'))),
         'wrong order')
    rows = read(folder/'records.json')
    need(pin(rows)==read(folder/'complete.json'),'unsealed')
    for i,row in zip(grant['ids'],rows,strict=True):
        t = roster()[i]
        dst = root/t['token']
        need(set(row)=={'ticket','positions','record'} and parent.score.valid(row['positions']) and
             encode(row['ticket'])==encode(t)==encode(read(dst/'ticket.json')) and not (dst/'error.txt').exists() and
             encode(row)==encode(read(dst/'receipt.json')) and
             pin(motion.measure_row(src[i],row['record']['motion']))==pin(row['record']),'unmatched measurement')
    return rows


def preflight():
    parent.preflight()
    print('MOTION',pin(roster()),len(roster()),flush=True)


def run(root,archive,source,phase,pilot,ledger,permit):
    preflight()
    grant = order(phase,pilot,ledger)
    need(all(p.name=='trials' and p.resolve()==p for p in (root,archive,source)) and len({root,archive,source})==3
         and pin(grant)==permit==pin(read(root.parent/(phase+'.permit'))),'authorization')
    if phase=='pilot':
        root.mkdir()
    else:
        need(pin(collect(root,order('pilot'),archive,source))==pilot,'pilot changed')
    session = root/phase
    session.mkdir()
    save(session/'assigned.json',grant)
    inputs = checked_source(archive,source,grant)
    need(cpu.g.configure(session)==cpu.g.prior()['stack'],'simulator stack changed')
    ids = grant['ids']
    need(not any((root/roster()[i]['token']).exists() or (root/roster()[i]['token']).is_symlink() for i in ids),
         'prior issuance')
    n = grant['workers']
    rows = []
    with ProcessPoolExecutor(max_workers=n,mp_context=multiprocessing.get_context('spawn')) as pool:
        for offset in range(0,len(ids),n):
            rows.extend(pool.map(execute,[(root,archive,source,i,inputs[i]) for i in ids[offset:offset+n]]))
            print('MEASURED',len(rows),flush=True)
    save(session/'records.json',rows)
    save(session/'complete.json',pin(rows))
    print('SEALED',phase,len(rows),pin(collect(root,grant,archive,source)),flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=('preflight','pilot','rest'))
    for k in ('root','source','archive'):
        p.add_argument('--'+k,type=Path)
    for k in ('permit','pilot','ledger'):
        p.add_argument('--'+k)
    args = p.parse_args()
    if args.phase=='preflight':
        preflight()
    else:
        run(args.root,args.archive,args.source,args.phase,args.pilot,args.ledger,args.permit)
