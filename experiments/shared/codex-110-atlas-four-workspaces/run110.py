"""Only dispatch admitted *new* clean keys. Rebuild the published table without a simulator separately."""
from __future__ import annotations

import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

from gate110 import HERE, admission, base, configure, encode, locked, need, prior, read, report, save, sha

PIN = 'a85c13c53e26481c5bd0d9a9c44b195f89094fec149619b6f5f50322930ec1f1'
SHARDS = 3


def dispatch():
    plan = locked()
    proof = read(HERE/'admission.json')
    need(sha(encode(proof)) == PIN and encode(report(plan, proof['rows'])) == encode(proof), 'gate drift')
    return plan, proof


def branch(plan, proof, slot):
    need(type(slot) is int and slot in proof['new_slots'], 'not an admitted new key')
    job = plan['jobs'][slot]
    t = base.sim.Trial(job['scene'], job['init'], job['goal'])
    need(slot == job['slot'] and not job['reuse'] and
         job['key'] == t.key(budget=plan['budget'], **plan['identity']), 'wrong trial')
    return t, job['key'], proof['rows'][slot//4]


def replay(root, slot):
    plan, proof = dispatch()
    t, key, pair = branch(plan, proof, slot)
    folder = root/key
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and not os.environ.get('ATLAS_POLICY_DEVICE'), 'CPU only')
    save(folder/'replay.lock', key)
    commands = np.load(folder/'actions.npy', allow_pickle=False)
    env = admission.handover(t, folder, None, pair)
    try:
        actions, physical, detail, online = base.sim.episode(env, t, plan['budget'], replay=commands)
    finally:
        env.close()
    primary = read(folder/'primary.json')
    need(online is None and np.array_equal(actions, commands) and encode(primary['physical']) == encode(physical)
         and len(detail['states']) == plan['budget'] and set(detail) | {'clock'} == set(primary['private'])
         and all(encode(primary['private'][k]) == encode(v) for k, v in detail.items()), 'action or physical drift')
    save(folder/'replay.json', dict(key=key, digest=sha(encode(physical))))


def run_one(plan, proof, slot, root, client, egl):
    t, key, pair = branch(plan, proof, slot)
    folder = root/key
    folder.mkdir()
    save(folder/'attempt.json', dict(slot=slot, key=key, admission=PIN))
    env = admission.handover(t, folder, egl, pair)
    try:
        actions, physical, detail, online = base.sim.episode(env, t, plan['budget'], client=client)
    finally:
        env.close()
        del env
        gc.collect()
    with (folder/'actions.npy').open('xb') as stream:
        np.save(stream, actions, allow_pickle=False)
    save(folder/'primary.json', dict(physical=physical, private=detail, online=online))
    cp = dict(os.environ, CUDA_VISIBLE_DEVICES='')
    for name in ('MUJOCO_EGL_DEVICE_ID', 'ATLAS_POLICY_DEVICE', 'ATLAS_TBD', 'ATLAS_QWEN', 'ATLAS_TBD_SOURCE'):
        cp.pop(name, None)
    subprocess.run([sys.executable, str(Path(__file__).resolve()), '--replay', str(root), '--slot', str(slot)],
                   check=True, timeout=210, env=cp)
    digest = sha(encode(physical))
    need(read(folder/'replay.json') == dict(key=key, digest=digest), 'replay receipt')
    ms = online.pop('worker_ms')
    need(len(ms) == len(online['query_ticks']) and np.isfinite(ms).all() and min(ms) >= 0, 'worker latency')
    online['worker_ms_p50_p95'] = np.percentile(ms, [50, 95]).tolist()
    base.clock(online, plan['horizon'])
    row = dict(key=key, goal=t.goal, condition=t.condition, physical=physical, online=online, replay=digest, effect=None)
    base.breadth.checked_result(base.breadth.item(t.scene_id, t.init, t.goal, pair['cpu'][0]['end']),
                               row, plan['budget'], plan['identity'])
    save(folder/'receipt.json', row)
    print('VERIFIED', slot, t.scene_id, t.goal, flush=True)


def run(args):
    plan, proof = dispatch()
    slots = proof['new_slots'][args.shard::SHARDS]
    root = args.run.resolve()
    root.mkdir(parents=True, exist_ok=True)
    worker = root/f'shard-{args.shard}'
    worker.mkdir()
    save(worker/'dispatch.json', slots)
    need(configure(worker) == prior()['stack'], 'simulator mismatch')
    path = base.gate.NATIVE.entry
    with base.sim.exclusive_device(args.gpu) as egl, \
            base.sim.policy_worker(path, args.worker_python, args.dependencies) as client:
        base.gate.handshake(client.info, path.read_bytes(), base.gate.NATIVE)
        client.smoke_check()
        print('WARMUP VERIFIED', flush=True)
        for slot in slots:
            run_one(plan, proof, slot, root, client, egl)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument('--replay', type=Path)
    m.add_argument('--run', type=Path)
    p.add_argument('--slot', type=int)
    p.add_argument('--shard', type=int, choices=range(SHARDS))
    p.add_argument('--gpu', type=int)
    p.add_argument('--worker-python', type=Path)
    p.add_argument('--dependencies')
    args = p.parse_args()
    if args.replay:
        replay(args.replay.resolve(), args.slot)
    else:
        need(args.shard is not None and args.gpu is not None, 'missing worker selection')
        run(args)
