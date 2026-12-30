"""Equal-budget tabletop counterfactuals. Reuse the exact 293 controller and 267 reset gate."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing
import os
from pathlib import Path
import sys
import traceback
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read319 as audit
from read319 import pin, need, read, score, card, grant, roster, PILOT
import run318 as camera
from run318 import control, sha, encode, save
import run293 as crossed


def preflight():
    camera.preflight()
    need(crossed.w is control.w and crossed.score is score and score.ENDS==(280,560,840) and
         tuple(control.w.pc.ATOMS)==score.ATOMS and control.w.pc.N==280 and control.w.STEPS==560,
         'controller mismatch')
    q = grant('pilot',PILOT)
    need(q['plan']=='c3477bb8efcdf83ee57292c06e018115664d2f84b8fbdd5f2364dae58380c065','different pilot')
    print('MATCHED',q['plan'],pin(q),flush=True)


def source_check(source,phase,views):
    need(source.name=='trials' and source.resolve(strict=True)==source and
         read(source/phase/'complete.json')==views and
         camera.collect(source,camera.order(phase,None if phase=='pilot' else PILOT))==views,
         'incomplete parent capture')


def evidence(source,t):
    s = t['source']
    j = control.job(s['index'])
    src = source/s['token']
    need(src.resolve(strict=True)==src and s['key']==j['key'] and j['reset']==t['reset'] and
         j['scene']==t['scene'] and j['goal']==t['branch'] and sha((src/'episode.bddl').read_bytes())==j['bddl'] and
         pin(read(src/'receipt.json'))==s['sample'] and not (src/'error.txt').exists(),'source changed')
    original = camera.inputs()[1][s['index']]['physical']
    states = read(src/'history.json')
    need(len(states)==560 and pin(states)==original['states'] and states[279]==t['handback'],'wrong reset trace')
    tape = np.load(src/'private.npy',allow_pickle=False)
    need(camera.validate_tape(s,tape)==s['prefix'],'wrong parent commands')
    return j,src,original,tape[:280].copy(),pin(states[:280])


def execute(payload):
    root,source,t,phase,replay = payload
    folder = root/t['key']
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         os.environ.get('LIBERO_CONFIG_PATH')==str(root/phase/'config') and not (root.parent/'STOP').exists(),
         'invalid runtime or stopped')
    if replay:
        need(read(folder/'ticket.json')==t,'wrong replay ticket')
        save(folder/'replay.lock',t)
    else:
        folder.mkdir()
        save(folder/'ticket.json',t)
    env = None
    try:
        j,src,old,prefix,trace = evidence(source,t)
        env,scene = control.handover(j,src,True)
        tape = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        data,u,elapsed = crossed.episode(env,scene,t,prefix,tape)
        need(data['states'][0]==trace and data['commands'][0]==t['source']['prefix'] and
             data['ends'][0]==t['handback'],'prefix drift')
        if not replay:
            with (folder/'actions.npy').open('xb') as f:
                np.save(f,u,allow_pickle=False)
            save(folder/'primary.json',dict(physical=data,elapsed_ns=elapsed))
            return t['key']
        primary = read(folder/'primary.json')
        need(u.tobytes()==tape.tobytes() and encode(primary['physical'])==encode(data),'independent replay drift')
        row = dict(primary,ticket=t,replay=pin(data))
        score.verify(t,row,card.names(j['scene']),old)
        save(folder/'receipt.json',row)
        return row
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as out:
            out.write(traceback.format_exc())
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def collect(root,source,q):
    phase,views = q['phase'],q['views']
    session = root/phase
    need(pin(read(session/'assigned.json'))==pin(q)==pin(read(root.parent/(phase+'.permit'))),'wrong release')
    rows = read(session/'records.json')
    for t,row in zip(roster(phase,views),rows,strict=True):
        j,src,old,prefix,trace = evidence(source,t)
        dst = root/t['key']
        d = row['physical']
        tape = np.load(dst/'actions.npy',allow_pickle=False)
        need(dst.resolve(strict=True)==dst and read(dst/'ticket.json')==read(dst/'replay.lock')==t and
             not (dst/'error.txt').exists() and pin(row)==pin(read(dst/'receipt.json')) and
             pin(read(dst/'primary.json'))==pin(dict(physical=d,elapsed_ns=row['elapsed_ns'])) and
             crossed.modes(t,tape)==d['modes'] and tape[:280].tobytes()==prefix.tobytes() and
             [sha(tape[:k].tobytes()) for k in score.ENDS]==d['commands'] and d['states'][0]==trace,
             'archive or source drift')
    doc = audit.report(phase,views,rows)
    need(doc['evidence']['ledger']==pin(rows),'joint readback failed')
    return pin(rows)


def run(root,source,q,permit):
    preflight()
    phase,views = q['phase'],q['views']
    need(root.name=='trials' and root.resolve()==root and source.parent!=root.parent and
         pin(q)==permit==pin(read(root.parent/(phase+'.permit'))) and not (root.parent/'STOP').exists(),
         'invalid roots or grant')
    source_check(source,phase,views)
    if phase=='pilot':
        root.mkdir()
    else:
        need(collect(root,source,grant('pilot',PILOT))==q['parent']==read(root/'pilot/complete.json'),
             'wrong pilot evidence')
    jobs = roster(phase,views)
    session = root/phase
    session.mkdir()
    save(session/'assigned.json',q)
    need(control.cpu.g.configure(session)==control.cpu.g.prior()['stack'],'stack changed')
    need(not any((root/t['key']).exists() or (root/t['key']).is_symlink() for t in jobs),'prior issuance')
    n = q['workers']
    for replay in (False,True):
        rows = []
        with ProcessPoolExecutor(max_workers=n,mp_context=multiprocessing.get_context('spawn')) as pool:
            for offset in range(0,len(jobs),n):
                need(not (root.parent/'STOP').exists(),'stopped')
                batch = [(root,source,t,phase,replay) for t in jobs[offset:offset+n]]
                rows.extend(pool.map(execute,batch))
                print('REPLAY' if replay else 'PRIMARY',len(rows),flush=True)
        if not replay:
            need(rows==[t['key'] for t in jobs],'changed primary order')
    save(session/'records.json',rows)
    seal = collect(root,source,q)
    need(seal==pin(rows),'unmatched final archive')
    save(session/'complete.json',seal)
    print('SEALED',phase,len(rows),seal,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=['preflight','pilot','rest'])
    p.add_argument('--root',type=Path)
    p.add_argument('--source',type=Path)
    p.add_argument('--views')
    p.add_argument('--parent')
    p.add_argument('--permit')
    a = p.parse_args()
    if a.phase=='preflight':
        preflight()
    else:
        run(a.root,a.source,grant(a.phase,a.views,a.parent),a.permit)
