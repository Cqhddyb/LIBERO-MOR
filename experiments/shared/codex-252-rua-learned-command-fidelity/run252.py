"""Controller-free CPU replay with disjoint leases for control, pilot and remaining pairs."""
from __future__ import annotations

import argparse
import gc
import json
import os
import re
from pathlib import Path
import subprocess
import sys

import numpy as np
import plan252 as panel
from plan252 import HERE, MODES, SOURCES, api, encode, need, p, read, save, sha
from run201 import admission, configure, prior, sim, verify_assets

PLAN = 'a62e0c0935c58987cfe63a0346d4e545fa19f2495dd9fe60d93d1b3333b1abb4'
PARTS = ('control','pilot',*(f'shard{i}' for i in range(6)))
CODECS = ('f32',*MODES)


def inventory():
    plan, stamp = panel.locked()
    proof = read(HERE/'tapes.json')
    need(stamp == PLAN and api.pin(proof) == panel.TAPES, 'wrong release')
    return [dict(r,proof=x) for r,x in zip((r for g in plan['groups'] for r in g['rows']),proof,strict=True)]


def tasks(phase):
    need(phase in PARTS, 'unregistered phase')
    if phase in ('control','pilot'):
        return [[k,m] for k in range(2) for m in (('f32',) if phase == 'control' else MODES)]
    return [[2*g+side,m] for g in range(1+int(phase[-1]),63,6) for side in (0,1) for m in CODECS]


def order(phase,control,pilot):
    need((phase == 'control') == (control is None) and (phase in ('control','pilot')) == (pilot is None),
         'missing or unexpected credential')
    need(all(isinstance(k,str) and re.fullmatch('[0-9a-f]{64}',k)
             for k in (control,pilot) if k is not None), 'malformed prerequisite')
    return dict(plan=PLAN,phase=phase,control=control,pilot=pilot,tasks=tasks(phase))


def safe_file(folder,name):
    path = folder/name
    need(path.resolve(strict=True) == path and path.is_file() and path.stat().st_uid == os.getuid(), 'not an original')
    return path


def recover(roots, row):
    i = row['slot']
    trial, reset, old = p.task(i)
    root = roots[row['source']]/row['parent']
    meta = json.loads(safe_file(root,'receipt.json').read_bytes())
    stamped = json.loads(safe_file(root,'replay.json').read_bytes())
    raw = json.loads(safe_file(root,'primary.json').read_bytes())
    states = raw['private']['states']
    tape = np.load(safe_file(root,'actions.npy'),allow_pickle=False)
    need(row['parent'] == old['parent'] == meta['result']['key'] and
         row['physical'] == old['receipt'] == meta['result']['replay'] == api.pin(meta['result']['physical'])
         == api.pin(raw['physical']) and stamped == dict(key=row['parent'],digest=row['physical']) and
         old['prefix'] == dict(commands=sha(tape.tobytes()),states=api.pin(states),end=states[-1]) and
         api.proof(tape,states,i,row['source']) == row['proof'], 'wrong primary motion or replay')
    return trial,reset,tape,states,raw['physical']


def ticket(row,mode):
    need(mode in CODECS,'unknown codec')
    key = row['keys'][mode] if mode != 'f32' else api.pin(['identity-check-252',row['physical']])
    return dict(plan=PLAN,key=key,slot=row['slot'],mode=mode,parent=row['parent'])


def measure(trial, reset, tape, directory):
    directory.mkdir()
    admission.task_file(trial.scene, trial.init, trial.goal, directory)
    env = admission.handover(trial,directory,None,reset)
    try:
        applied, physical, detail, online = sim.episode(env,trial,280,replay=tape)
        need(online is None and applied.tobytes() == tape.tobytes() and
             sha(tape.tobytes()) == physical['commands_sha256'] and api.pin(detail['states']) == physical['states_sha256']
             and len(detail['states']) == 280 and detail['states'][-1] == physical['end'], 'replay corrupted')
        return physical, detail['states']
    finally:
        env.close()
        del env
        gc.collect()


def play(directory, roots, row, mode, audit=False):
    t, reset, raw, reference, base = recover(roots,row)
    tag = ticket(row,mode)
    if audit:
        need(mode in MODES and read(directory/'ticket.json') == tag, 'no original assignment')
        sent = np.load(directory/'transmitted.npy',allow_pickle=False)
    else:
        directory.mkdir()
        save(directory/'ticket.json',tag)
        sent = raw.copy() if mode == 'f32' else api.transform(raw,mode)
        with (directory/'transmitted.npy').open('xb') as stream:
            np.save(stream,sent,allow_pickle=False)
    wire = None if mode == 'f32' else api.verify(raw,sent,mode)
    need(sha(sent.tobytes()) == row['proof']['original' if mode == 'f32' else mode], 'wrong command hash')
    physical, states = measure(t,reset,sent,directory/('independent' if audit else 'simulation'))
    change = api.divergence(reference,states,wire['first'] if wire else None)
    need(api.pin(states[:120]) == row['proof']['states'], 'mismatched state prefix')
    if mode == 'f32':
        need(encode(physical) == encode(base) and states == reference, 'failed f32 control')
    result = dict(ticket=tag, wire=wire, change=change, prefix=row['proof']['states'],
                  physical=physical, replay=api.pin(physical))
    if audit:
        need(encode(result) == encode(read(directory/'measured.json')) and states == read(directory/'states.json'),
             'independent physical mismatch')
        save(directory/'verified.json',api.pin(result))
    else:
        save(directory/'states.json',states)  # private; never part of a receipt
        save(directory/'measured.json',result)
    return result


def inspect(root, rows, phase, roots):
    results = []
    for k, mode in tasks(phase):
        row = rows[k]
        tag = ticket(row,mode)
        directory = root/tag['key']
        record = read(directory/'measured.json')
        need(tag == read(directory/'ticket.json') == record['ticket'] and api.pin(record['physical']) == record['replay']
             and (record['replay'] == row['physical'] if mode == 'f32' else
                  read(directory/'verified.json') == api.pin(record)), 'unsealed receipt')
        _,_,raw,reference,base = recover(roots,row)
        sent = np.load(directory/'transmitted.npy',allow_pickle=False)
        api.validate(sent)
        wire = api.verify(raw,sent,mode) if mode in MODES else None
        states = read(directory/'states.json')
        change = api.divergence(reference,states,wire['first'] if wire else None)
        physical = record['physical']
        need(sha(sent.tobytes()) == physical['commands_sha256'] == row['proof']['original' if mode == 'f32' else mode]
             and api.pin(states[:120]) == row['proof']['states'] == record['prefix']
             and api.pin(states) == physical['states_sha256'] and states[-1] == physical['end']
             and encode(wire) == encode(record['wire']) and encode(change) == encode(record['change']),
             'inconsistent archived record')
        if mode == 'f32':
            need(states == reference and encode(physical) == encode(base) and sent.tobytes() == raw.tobytes(),
                 'reference mismatch')
        results.append(record)
    return results


def earlier(root,rows,phase,control,pilot,roots):
    requested = order(phase,control,pilot)
    need(root.exists() == (phase != 'control'), 'unexpected output root')
    for part, pin in [('control',control),('pilot',pilot)]:
        if pin is None:
            continue
        sealed = inspect(root,rows,part,roots)
        need(read(root/part/'assigned.json') == order(part,None if part == 'control' else control,None) and
             api.pin(sealed) == pin == read(root/part/'complete.json') and
             encode(sealed) == encode(read(root/part/'receipts.json')), 'missing prerequisite')
    need(not (root/phase).exists() and all(not (root/ticket(rows[i],m)['key']).exists()
         for i,m in requested['tasks']), 'attempted or unresolved')
    return requested


def main(a):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and not set(sys.modules).intersection({'torch','mujoco','libero'})
         and all(os.environ.get(k) == '1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')),
         'CPU-only single-thread replay required')
    roots = {k:getattr(a,k) for k in SOURCES}
    need(all(r.resolve(strict=True) == r and r.is_dir() for r in roots.values()), 'not original paths')
    rows = inventory()
    need(verify_assets() == 124,'unexpected assets')
    if a.phase == 'preflight':
        need(not any((a.out,a.permit,a.audit,a.control,a.pilot)), 'preflight cannot execute')
        for r in rows:
            recover(roots,r)
        print('recovered',len(rows),PLAN,panel.TAPES,flush=True)
        return
    root = a.out
    need(root is not None and root.is_absolute() and root.resolve() == root and all(not root.is_relative_to(r) and
         not r.is_relative_to(root) for r in roots.values()), 'output overlap')
    request = order(a.phase,a.control,a.pilot)
    need(a.permit == api.pin(request) and encode(read(root.parent/(a.phase+'.permit'))) == encode(request),
         'wrong permit')
    session = root/a.phase
    if a.audit:
        need(a.phase != 'control' and read(session/'assigned.json') == request, 'missing parent')
        child = session/'recount'
        child.mkdir()
        need(configure(child) == prior()['stack'], 'changed CPU stack')
        for i,m in request['tasks']:
            if m != 'f32':
                play(root/ticket(rows[i],m)['key'],roots,rows[i],m,True)
        return
    need(earlier(root,rows,a.phase,a.control,a.pilot,roots) == request, 'incorrect phase')
    root.mkdir(exist_ok=a.phase != 'control')
    session.mkdir()
    save(session/'assigned.json',request)
    need(configure(session) == prior()['stack'], 'wrong simulation stack')
    for i, mode in request['tasks']:
        row = rows[i]
        play(root/ticket(row,mode)['key'],roots,row,mode)
        print('recorded',i,mode,flush=True)
    if a.phase != 'control':
        subprocess.run([sys.executable,'-B','-u',str(Path(__file__).resolve()),*sys.argv[1:],'--audit'],
                       timeout=1800,check=True)
    results = inspect(root,rows,a.phase,roots)
    save(session/'receipts.json',results)
    save(session/'complete.json',api.pin(results))
    print('verified',a.phase,len(results),api.pin(results),flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('phase',choices=('preflight',*PARTS))
    ap.add_argument('--out',type=Path)
    for policy in SOURCES:
        ap.add_argument('--'+policy,type=Path,required=True)
    ap.add_argument('--permit')
    ap.add_argument('--control')
    ap.add_argument('--pilot')
    ap.add_argument('--audit',action='store_true')
    main(ap.parse_args())
