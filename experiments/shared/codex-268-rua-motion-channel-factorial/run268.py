"""Paired XYZ-only and rotation-only OSC changes. No policy, rendering or new identity runs."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from importlib.metadata import distribution, version
import multiprocessing
import os
from pathlib import Path
import re
import sys
import traceback

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan268 as plan
from plan268 import FIRST,api,encode,need,old,read,save,sha,split

PLAN = '10e4f5c03579691ef5188ec435697ae5e398148442784066af7571ada8647ad5'


@lru_cache(None)
def registry():
    jobs,pin = plan.locked()
    need(pin==PLAN and len(jobs)==504,'unregistered panel')
    return jobs,old.inventory()


def order(phase,pilot):
    jobs,_ = registry()
    need(phase in ('pilot','rest') and (phase=='pilot')==(pilot is None) and
         (pilot is None or re.fullmatch('[a-f0-9]{64}',pilot)),'wrong prerequisite')
    ids = list(range(FIRST) if phase=='pilot' else range(FIRST,len(jobs)))
    return dict(plan=PLAN,phase=phase,pilot=pilot,ids=ids,items=api.pin([jobs[i] for i in ids]))


def entry(i):
    jobs,rows = registry()
    need(type(i) is int and 0<=i<len(jobs),'index out of range')
    j = jobs[i]
    row = rows[j['row']]
    need(j['index']==i and all(j[k]==row[k] for k in ('source','parent','slot')),'different source')
    return j,row,dict(index=i,key=j['key'],plan=PLAN)


def verify_stack():
    module = Path(distribution('robosuite').locate_file('robosuite/controllers/osc.py'))
    need(sha(module.read_bytes())==plan.OSC and all(version(k)==v for k,v in old.prior()['stack'].items())
         and old.verify_assets()==124,'asset or controller drift')


def prepare(tape,j):
    tx = split.transform(tape,j['axis'],j['mode'])
    split.verify(tape,tx,j['axis'],j['mode'])
    need(sha(tx.tobytes())==j['commands'],'different commands')
    return tx


def receipt(i,tape,tx,reference,states,physical):
    j,row,tag = entry(i)
    wire = split.verify(tape,tx,j['axis'],j['mode'])
    change = api.divergence(reference,states,wire['first'])
    prefix = api.pin(states[:120])
    need(sha(tape.tobytes())==row['proof']['original'] and prefix==row['proof']['states'] and
         sha(tx.tobytes())==j['commands']==physical['commands_sha256'] and
         api.pin(states)==physical['states_sha256'] and states[-1]==physical['end'],'wrong source, prefix or stream')
    return dict(ticket=tag,wire=wire,change=change,prefix=prefix,physical=physical,replay=api.pin(physical))


def execute(payload):
    root,roots,i,replay = payload
    j,row,tag = entry(i)
    folder = root/j['key']
    step = 'pilot' if i<FIRST else 'rest'
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and
         os.environ.get('LIBERO_CONFIG_PATH')==str(root/step/'config'),'wrong CPU session')
    if replay:
        need(encode(read(folder/'ticket.json'))==encode(tag) and not (folder/'error.txt').exists() and
             (folder/'primary.json').is_file() and (folder/'states.json').is_file(),'incomplete primary ticket')
        save(folder/'replay.lock',tag)
    else:
        folder.mkdir()
        save(folder/'ticket.json',tag)
    try:
        t,reset,tape,reference,_ = old.recover(roots,row)
        if replay:
            tx = np.load(folder/'sent.npy',allow_pickle=False)
            split.verify(tape,tx,j['axis'],j['mode'])
            need(sha(tx.tobytes())==j['commands'],'changed tape')
        else:
            tx = prepare(tape,j)
            with (folder/'sent.npy').open('xb') as f:
                np.save(f,tx,allow_pickle=False)
        physical,states = old.measure(t,reset,tx,folder/('replay' if replay else 'initial'))
        result = receipt(i,tape,tx,reference,states,physical)
        if not replay:
            save(folder/'states.json',states)
            save(folder/'primary.json',result)
            return j['key']
        need(encode(result)==encode(read(folder/'primary.json')) and states==read(folder/'states.json'),
             'independent replay drift')
        save(folder/'verified.json',api.pin(result))
        return result
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as out:
            out.write(traceback.format_exc())
        raise


def inspect(root,roots,i):
    j,row,tag = entry(i)
    folder = root/j['key']
    need(not (folder/'error.txt').exists() and encode(read(folder/'ticket.json'))==encode(tag)==
         encode(read(folder/'replay.lock')),'incomplete attempt')
    data = read(folder/'primary.json')
    _,_,tape,reference,_ = old.recover(roots,row)
    tx = np.load(old.safe_file(folder,'sent.npy'),allow_pickle=False)
    doc = receipt(i,tape,tx,reference,read(folder/'states.json'),data['physical'])
    need(encode(doc)==encode(data) and api.pin(doc)==read(folder/'verified.json'),'stale verification')
    return doc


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
        jobs,rows = registry()
        for i,r in enumerate(rows):
            _,_,tape,_,_ = old.recover(roots,r)
            for j in jobs[4*i:4*i+4]:
                prepare(tape,j)
        print('READY',PLAN,len(rows),len(jobs),plan.OSC)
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
