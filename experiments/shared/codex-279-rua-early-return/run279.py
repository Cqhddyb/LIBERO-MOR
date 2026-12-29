"""Run registered, non-duplicate early returns through Hybrid and independently replay commands."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
import gzip
import json
import multiprocessing
import os
from pathlib import Path
import re
import sys
import traceback

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan279 as plan
from plan279 import HERE,early,axes,old,api,need,encode,read,save,sha
import vla_diag_atlas_session as sim

PLAN = '636d3612ab8213d8711108377727fcbb0bd5ab0b6a6ac8086bc845af525bb3c3'


@lru_cache(None)
def registry():
    jobs,stamp = plan.locked()
    need(stamp==PLAN and len(jobs)==126,'unregistered motion')
    return jobs,axes.registry()[1]


def entry(i):
    jobs,rows = registry()
    need(type(i) is int and 0<=i<len(jobs),'bad job')
    j = jobs[i]
    return j,rows[j['row']],dict(index=i,key=j['key'],plan=PLAN)


def order(phase,pilot):
    jobs,_ = registry()
    need(phase in ('pilot','rest') and (phase=='pilot')==(pilot is None) and
         (pilot is None or re.fullmatch('[a-f0-9]{64}',pilot)),'wrong prerequisite')
    ids = list(range(4) if phase=='pilot' else range(4,len(jobs)))
    return dict(plan=PLAN,phase=phase,pilot=pilot,ids=ids,items=api.pin([jobs[i] for i in ids]))


def prepare(j,tape,states,original):
    need(j['mode'] in early.MODES,'unknown mode')
    fire = early.trigger(tape) if j['mode']=='command' else original['process']['terminal']['strict_first']
    stop = fire or 280
    tx = early.hold(tape,fire)
    need(fire==j['trigger'] and sha(tx.tobytes())==j['commands'] and api.pin(states[:stop])==j['states'] and
         sha(tx[:stop].tobytes())==j['prefix'] and sha(tx[stop-1,6:].tobytes())==j['gripper'] and
         ('key' in j)==(stop<280),'prior trajectory or trigger changed')
    return tx


def control(t):
    return dict(event=early.expected(t),skill=t,direct=280-t,stale_refused=True)


def primary(t,reset,tape,tx,j,folder):
    folder.mkdir()
    old.admission.task_file(t.scene,t.init,t.goal,folder)
    env = old.admission.handover(t,folder,None,reset)
    try:
        initial = env.env._get_observations()
        rec = sim.TransferRecorder(env,t.recorder_scene_id,t.goal,280)
        target = sim.bank.inst(t.scene.assignments(t.goal)[0][0])
        bid = env.env.obj_body_id[target]
        z0 = float(rec.d.xpos[bid,2])
        states,window,heights = [],[],[]
        def step(cmd):
            i = len(states)
            need(i<280 and cmd.dtype==np.float32 and cmd.tobytes()==tx[i].tobytes(),'wrong applied action')
            obs,_,_,_ = env.env.step(cmd.copy())
            sim.check_sim_healthy(env)
            states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
            if i<10:
                heights.append(float(rec.d.xpos[bid,2]))
            if i>=270:
                window.append(sim.atom_codes(env,rec,t.scene))
            rec.tick(cmd[-1])
            return obs
        def judge():
            return len(states)>=10 and all(rec.satisfied[-10:]) and not any(rec.fingers[-10:])
        log = early.drive(t.prompt,initial,step,tape,privileged=judge if j['mode']=='privileged' else None)
        need(log==control(j['trigger']) and len(states)==280,'handover drift')
        process = rec.finish()
        process.pop('clock')
        before = dict(touched=any(target in frame for frame in rec.robot_touch[:10]),
                      grasped=any(k<=10 for k in process['stable_grips'][target]),lifted_30mm=max(heights)-z0>=.03)
        physical = dict(process=process,endpoint=sim.terminal_readout(window,None),pretrigger=before,
                        commands_sha256=sha(tx.tobytes()),states_sha256=api.pin(states),end=states[-1],actuation=None)
        return physical,states,log
    finally:
        env.close()
        del env
        gc.collect()


def receipt(i,reference,states,physical,log):
    j,r,ticket = entry(i)
    stop = j['trigger']
    need(len(reference)==len(states)==280 and reference[:stop]==states[:stop] and
         api.pin(states[:stop])==j['states'] and physical['commands_sha256']==j['commands'] and
         api.pin(states)==physical['states_sha256'] and states[-1]==physical['end'] and
         encode(log)==encode(control(stop)),'wrong prefix, motion or return')
    first = physical['process']['terminal']['strict_first']
    need(j['mode']!='privileged' or first==stop,'wrong privileged timing')
    changed = next((k for k,(a,b) in enumerate(zip(reference,states,strict=True),1) if a!=b),None)
    return dict(ticket=ticket,host=log,prefix=j['states'],first_state_change=changed,
                physical=physical,replay=api.pin(physical))


def execute(args):
    root,roots,i,replay = args
    j,r,tag = entry(i)
    folder = root/j['key']
    phase = 'pilot' if i<4 else 'rest'
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and
         os.environ.get('LIBERO_CONFIG_PATH')==str(root/phase/'config'),'wrong CPU session')
    if replay:
        need(read(folder/'ticket.json')==tag and not (folder/'error.txt').exists() and
             (folder/'primary.json').is_file() and (folder/'states.json').is_file(),'incomplete primary ticket')
        save(folder/'replay.lock',tag)
    else:
        folder.mkdir()
        save(folder/'ticket.json',tag)
    try:
        trial,reset,tape,reference,original = old.recover(roots,r)
        tx = prepare(j,tape,reference,original)
        if replay:
            applied = np.load(old.safe_file(folder,'sent.npy'),allow_pickle=False)
            need(applied.tobytes()==tx.tobytes(),'transmission mismatch')
            physical,states = old.measure(trial,reset,applied,folder/'replay')
            log = control(j['trigger'])
        else:
            with (folder/'sent.npy').open('xb') as f:
                np.save(f,tx,allow_pickle=False)
            physical,states,log = primary(trial,reset,tape,tx,j,folder/'initial')
        record = receipt(i,reference,states,physical,log)
        if not replay:
            save(folder/'states.json',states)
            save(folder/'primary.json',record)
            return j['key']
        need(encode(record)==encode(read(folder/'primary.json')) and states==read(folder/'states.json'),
             'independent physics drift')
        save(folder/'verified.json',api.pin(record))
        return record
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as f:
            f.write(traceback.format_exc())
        raise


def inspect(root,roots,i):
    j,r,tag = entry(i)
    folder = root/j['key']
    need(not (folder/'error.txt').exists() and encode(read(folder/'ticket.json'))==encode(tag)==
         encode(read(folder/'replay.lock')),'incomplete attempt')
    _,_,tape,ref,original = old.recover(roots,r)
    raw = read(folder/'primary.json')
    tx = np.load(old.safe_file(folder,'sent.npy'),allow_pickle=False)
    need(tx.tobytes()==prepare(j,tape,ref,original).tobytes(),'changed commands')
    data = receipt(i,ref,read(folder/'states.json'),raw['physical'],raw['host'])
    need(encode(raw)==encode(data) and api.pin(data)==read(folder/'verified.json'),'unbound receipt')
    return data


def verify_stack():
    axes.verify_stack()
    need(sim is old.sim,'unexpected replay implementation')


def preflight(roots):
    _,rows = registry()
    paths = json.loads(gzip.decompress((HERE/'plan.json.gz').read_bytes()))['paths']
    for i,r in enumerate(rows):
        _,_,tape,ref,original = old.recover(roots,r)
        for j in paths[2*i:2*i+2]:
            prepare(j,tape,ref,original)
    print('READY',PLAN,len(rows),len(paths),len(registry()[0]))


def previous(root,roots,pin):
    expected = order('pilot',None)
    out = root/'pilot'
    need(read(out/'assigned.json')==expected and read(out/'complete.json')==pin,'incomplete pilot')
    rows = [inspect(root,roots,i) for i in expected['ids']]
    need(api.pin(rows)==pin and encode(read(out/'receipts.json'))==encode(rows),'changed pilot')


def run(phase,root,roots,workers,pilot,permit):
    need(type(workers) is int and 1<=workers<=4 and root.is_absolute() and root==root.resolve() and
         all(not root.is_relative_to(r) and not r.is_relative_to(root) for r in roots.values()),'unsafe root')
    assignment = order(phase,pilot)
    ids = assignment['ids']
    jobs,_ = registry()
    need(api.pin(assignment)==permit and encode(read(root.parent/(phase+'.permit')))==encode(assignment),'wrong grant')
    if phase=='pilot':
        root.mkdir()
    else:
        previous(root,roots,pilot)
    need(not any((root/jobs[i]['key']).exists() or (root/jobs[i]['key']).is_symlink() for i in ids),'prior attempt')
    session = root/phase
    session.mkdir()
    save(session/'assigned.json',assignment)
    need(old.configure(session)==old.prior()['stack'],'changed simulation')
    for replay in (False,True):
        results = []
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
            for k in range(0,len(ids),workers):
                batch = ids[k:k+workers]
                for i,v in zip(batch,pool.map(execute,[(root,roots,i,replay) for i in batch]),strict=True):
                    results.append(v)
                    print('REPLAY' if replay else 'PRIMARY',i,flush=True)
        if not replay:
            need(results==[jobs[i]['key'] for i in ids],'missing primary')
    need(encode(results)==encode([inspect(root,roots,i) for i in ids]),'bad readback')
    save(session/'receipts.json',results)
    save(session/'complete.json',api.pin(results))
    print('SEALED',phase,len(results),api.pin(results),flush=True)


def main(a):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not {'torch','libero','mujoco'}&set(sys.modules) and
         all(os.environ.get(k)=='1' for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS')),'CPU only')
    roots = {k:getattr(a,k) for k in old.SOURCES}
    need(all(p.resolve(strict=True)==p and p.is_dir() for p in roots.values()),'indirect input')
    verify_stack()
    if a.phase=='preflight':
        need(not any((a.out,a.pilot,a.permit,a.workers)),'preflight cannot execute')
        preflight(roots)
        return
    run(a.phase,a.out,roots,a.workers,a.pilot,a.permit)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=('preflight','pilot','rest'))
    for k in old.SOURCES:
        parser.add_argument('--'+k,required=True,type=Path)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--workers',type=int)
    parser.add_argument('--permit')
    parser.add_argument('--pilot')
    main(parser.parse_args())
