"""Bind new writer paths to prior policy tapes. Never launch a policy or write into its directory."""
from __future__ import annotations

import argparse
from functools import lru_cache
import gc
import gzip
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-121-atlas-dual-transfer'))
import card121 as parent
import run121 as src
from run121 import bank, encode, need, read, save, sha
import vla_diag_atlas_session as sim
import vla_diag_rua_midchunk as audit

SOURCE = 'b8ae6595f6ecfbf65c1e97c96b1dca7f6476a71e9eac2f604e7686528b5b46b8'
LAYERS = ('transport','physics')


@lru_cache(None)
def records():
    plan,proof = parent.reference()
    root = parent.HERE
    parts = {-1:read(root/'pilot.json')}
    for j in range(parent.SHARDS):
        raw = gzip.decompress((root/f'shard{j}.json.gz').read_bytes())
        parts[j] = json.loads(raw)
        need(raw==encode(parts[j])+b'\n','changed shard format')
    card = parent.combine(plan,proof,parts)
    need(card['complete'] and sha(encode(card)+b'\n')==SOURCE and card==read(root/'card.json'), 'unverified parent')
    docs = {d['slot']:d for part in parts.values() for d in part}
    need(len(docs)==178 and all(tuple(d['result']['online']['query_ticks'])==audit.SOURCE for d in docs.values()),
         'incomplete or off-cadence')
    return plan,proof,docs


def schedule():
    plan,proof,docs = records()
    first = {}
    for k in proof['pairs']:
        first.setdefault(bank.SCENES[plan['jobs'][2*k]['scene']].arena,k)
    need(first==dict(living=0,main=1,kitchen=2,study=55), 'different physics sample')
    paths = {p:[vars(b) for b in audit.split(audit.SOURCE,560,280,p)] for p in audit.PATHS}
    contract = dict(parent=SOURCE, profile=audit.PROFILE, limit_ns=audit.LIMIT_NS, schedule=sha(encode(paths)))
    rows = []
    for i in sorted(docs):
        result = docs[i]['result']
        item = dict(slot=i, original=result['key'], tape=result['physical']['commands_sha256'],
                    physics=i//2 in first.values(), replay=result['replay'])
        rows.append(dict(item, key=sha(encode([contract,item]))))
    need(len({r['key'] for r in rows})==178 and sum(r['physics'] for r in rows)==8, 'roster drift')
    return dict(contract, rows=rows)


@lru_cache(None)
def locked():
    doc = read(HERE/'plan.json')
    need(encode(doc)==encode(schedule()), 'changed transport plan')
    return doc


def jobs(pilot):
    return [dict(key=sha(encode([r['key'],layer,path])),slot=r['slot'],layer=layer,path=path)
            for layer in LAYERS for r in locked()['rows'] if (r['slot']<2)==pilot and
            (layer=='transport' or r['physics']) for path in audit.PATHS]


def tape(source,slot):
    doc = records()[2][slot]
    ref = doc['result']
    folder = source/ref['key']
    need(folder.resolve(strict=True)==folder and all((folder/k).resolve(strict=True)==folder/k
         for k in ('actions.npy','receipt.json')), 'unexpected private input')
    need(encode(read(folder/'receipt.json'))==encode(doc), 'wrong original receipt')
    actions = np.load(folder/'actions.npy',allow_pickle=False)
    audit.validate(actions)
    need(audit.action_hash(actions)==ref['physical']['commands_sha256'] and
         audit.action_hash(actions[:12])==ref['physical']['dual']['prefix12'], 'wrong command tape')
    actions.setflags(write=False)
    return actions


def physics(slot,path,actions,folder):
    plan,proof,docs = records()
    trial,key,pair = src.branch(plan,proof,slot)
    expected = docs[slot]['result']
    need(key==expected['key'] and trial.condition=='clean' and trial.goal in ('ap-br','ar-bp'), 'wrong trial')
    scene = trial.scene
    src.admission.task_file(scene,trial.init,trial.goal,folder)
    env = src.admission.handover(trial,folder,None,pair)
    try:
        recorder = sim.TransferRecorder(env,trial.scene_id,trial.goal,560)
        owners = [bank.inst(scene.assignments(k)[0][0]) for k in sim.ATOMS]
        states,trace,window = [],[],[]

        def step(u):
            grip = float(u[-1])
            raw,_,_,_ = env.env.step(u)
            sim.check_sim_healthy(env)
            states.append(sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes()))
            codes = sim.atom_codes(env,recorder,scene)
            if len(states)>550:
                window.append(codes)
            recorder.tick(grip)
            trace.append([v+4*int(obj in recorder.fingers[-1]) for v,obj in zip(codes,owners,strict=True)])
            return raw

        row = audit.replay(actions,path,initial=env.env._get_observations(),step=step,instruction=trial.prompt)
        result = recorder.finish()
        result.pop('clock')  # Only the original episode includes policy calls.
        need(len(states)==560, 'incomplete backend')
        atoms = {k:''.join(map(str,col)) for k,col in zip(sim.ATOMS,zip(*trace,strict=True),strict=True)}
        actual = dict(process=result, endpoint=sim.terminal_readout(window,None), pretrigger=None,
                      commands_sha256=row['commands'], states_sha256=sha(encode(states)), end=states[-1],
                      actuation=None, dual=dict(atoms=atoms,prefix12=audit.action_hash(actions[:12])))
        need(encode(actual)==encode(expected['physical']), 'physical playback mismatch')
        return row,sha(encode(actual))
    finally:
        env.close()


def check(rows,pilot):
    need(len(rows)==(16 if pilot else 728), 'incomplete batch')
    seen = {}
    for item,job in zip(rows,jobs(pilot),strict=True):
        spec = records()[2][job['slot']]['result']
        need(set(item)=={'job','proof','run'} and encode(item['job'])==encode(job) and
             item['proof']==(spec['replay'] if job['layer']=='physics' else None), 'unbound physical evidence')
        path = job['path']
        z = item['run']
        ns = z['elapsed_ns']
        need(type(ns) is int and 0<ns<audit.LIMIT_NS, 'invalid elapsed time')
        hashes = {k:z[k] for k in ('prefix','split_head','split_tail','final')}
        need(all(type(v) is str and len(v)==64 and all(c in '0123456789abcdef' for c in v) for v in hashes.values())
             and hashes==seen.setdefault(job['slot'],hashes), 'different subsequences')
        grants = 24*path.count('S')
        expect = dict(path=path, ticks=560, tickets=48, returned=grants, actionable=grants-int(path[1]=='S'),
                      stale_rejected=True, commands=spec['physical']['commands_sha256'], elapsed_ns=ns, **hashes)
        need(encode(z)==encode(expect), 'invalid hand-back')
    return sha(encode(rows)+b'\n')


def run(source,root,pilot,pin):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and not os.environ.get('ATLAS_POLICY_DEVICE'), 'CPU only')
    need(not root.is_relative_to(source) and not source.is_relative_to(root), 'do not write into parent')
    if pilot:
        need(pin is None, 'pilot takes no pin')
    else:
        need(pin and check(read(HERE/'pilot.json',pin),True)==pin, 'unverified pilot')
    batch = jobs(pilot)
    root.mkdir(parents=True)
    need(src.configure(root)==src.prior()['stack'] and src.verify_assets()==124, 'physics stack changed')
    sources = {r['slot']:tape(source,r['slot']) for r in locked()['rows']}
    save(root/'release.json',dict(pilot_pin=pin,batch=sha(encode(batch))))
    rows = []
    for n,job in enumerate(batch):
        folder = root/job['key']
        folder.mkdir()
        save(folder/'attempt.json',job)
        slot,path = job['slot'],job['path']
        if job['layer']=='physics':
            entry,proof = physics(slot,path,sources[slot],folder)
            gc.collect()
        else:
            entry,proof = audit.replay(sources[slot],path),None
        item = dict(job=job,run=entry,proof=proof)
        save(folder/'result.json',item)
        rows.append(item)
        if job['layer']=='physics' or (n+1)%100==0:
            print(n+1,job['layer'],slot,path,flush=True)
    digest = check(rows,pilot)
    save(root/'result.json',rows)
    print('verified',len(rows),digest)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    phase = p.add_mutually_exclusive_group(required=True)
    phase.add_argument('--freeze',action='store_true')
    phase.add_argument('--pilot',type=Path,metavar='NEW_DIR')
    phase.add_argument('--rest',type=Path,metavar='NEW_DIR')
    p.add_argument('--pin')
    p.add_argument('--source',type=Path)
    a = p.parse_args()
    if a.freeze:
        save(HERE/'plan.json',schedule())
        print(sha(encode(locked())+b'\n'),len(jobs(True)),len(jobs(False)))
    else:
        run(a.source.resolve(strict=True),(a.pilot or a.rest).resolve(),a.pilot is not None,a.pin)
