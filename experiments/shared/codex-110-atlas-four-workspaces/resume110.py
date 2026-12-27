"""Verify platform equivalence *per start*, and never dispatch an old key under another name."""
from __future__ import annotations

import argparse
from copy import deepcopy
import os
from pathlib import Path
import subprocess

from gate110 import HERE, admission, base, configure, encode, need, prior, read, report, save, sha, verify_assets
from run110 import branch, dispatch, run_one, SHARDS

ALTERNATE = '14428d3b073b937e572c9784c5a35e20c0da2156324767d776b67f36d5395f40'
FIRST = '8e55b92d1d8116e67f6d55c89dcb50d08b0f12dc6c1159feb92b813b78b11420'


def platforms(plan, proof):
    """Reconstruct the second machine receipt from just the five changed camera hashes."""
    alt = deepcopy(proof)
    views = read(HERE/'alt_views.json')
    for row in alt['rows']:
        if row['start_id'] in views:
            for g in row['gpu']:
                g['rgb']['agentview'] = views[row['start_id']]
    need(sha(encode(alt)+b'\n') == ALTERNATE and report(plan, alt['rows']) == alt, 'alternate gate drift')
    ref = [r['cpu'] for r in proof['rows']]
    need(sha(encode(ref)+b'\n') == '040e05a716ff36e1c0ea59ab582588c5d5249bc435f06c911db9f45daf9066aa',
         'bad reference CPU layer')
    initial = read(HERE/'alt_cpu.json', '48f4f099db5728e2e4e61a0203bb95b1fa245045cef7e858a53942ac3618705e')
    for k, (old, target) in enumerate(zip(initial, ref, strict=True)):
        if plan['jobs'][k*4]['reuse']:
            need(old == target, 'read-only graph changed')
            continue
        t = plan['jobs'][k*4]
        scene = admission.bank.SCENES[t['scene']]
        need(not admission.cpu_reasons(scene, t['init'], old) and
             all(old[0][f] != target[0][f] for f in ('trace', 'end')), 'unverified original drift')
    return alt


def check_row(plan, proof, slot, row):
    trial, key, pair = branch(plan, proof, slot)
    item = base.breadth.item(trial.scene_id, trial.init, trial.goal, pair['cpu'][0]['end'])
    base.clock(row['online'], plan['horizon'])
    base.breadth.checked_result(item, row, plan['budget'], plan['identity'])
    need(row['key'] == key and set(row['physical']['process']['stable_grips']) ==
         {admission.bank.inst(trial.scene.assignments(trial.goal)[0][0])}, 'receipt is for another target')


def split(plan, proof):
    alt = platforms(plan, proof)
    check_row(plan, proof, 0, read(HERE/'first.json', FIRST))
    result = dict(reference=[], alternate=[])
    for i in proof['new_slots']:
        if i == 0:
            continue
        match = proof['rows'][i//4] == alt['rows'][i//4]
        result['alternate' if match else 'reference'].append(i)
    need([len(r) for r in result.values()] == [20, 55] and
         set(result['reference']) == set(range(40, 60)), 'unexpected cross-device allocation')
    return result


def exclusive(client, gpu):
    """Also check at episode boundaries: not all users of a shared server honour our advisory lock."""
    query = ['nvidia-smi', '-i', str(gpu), '--format=csv,noheader,nounits', '--query-compute-apps=pid']
    pids = {int(p) for p in subprocess.check_output(query, text=True, timeout=15).split()}
    return client.proc.pid in pids and pids <= {client.proc.pid, os.getpid()}


def policy_profile(client):
    # Reuse the six *synthetic* AT08r tests; archive the actual chunk hashes by device.
    gate = base.gate
    rows = []
    for tag in gate.TESTS:
        obs = gate.inputs(tag)
        client.reset()
        chunk, _ = client.predict(obs)
        rows.append(dict(tag=tag, query=sha(gate.packet(obs, client.spec)), chunk=sha(chunk.astype('<f4').tobytes()),
                         min=float(chunk.min()), max=float(chunk.max())))
    return gate.report(rows, gate.NATIVE)


def run(args):
    plan, proof = dispatch()
    slots = split(plan, proof)[args.layer][args.shard::SHARDS]
    root = args.run.resolve()
    root.mkdir(parents=True, exist_ok=True)
    remaining = []
    for i in slots:
        folder = root/plan['jobs'][i]['key']
        if folder.exists():
            need(read(folder/'attempt.json')['slot'] == i, 'existing unregistered attempt')
            check_row(plan, proof, i, read(folder/'receipt.json'))
            print('ALREADY VERIFIED', i, flush=True)
        else:
            remaining.append(i)
    if not remaining:
        return
    session = root/f'{args.layer}-{args.shard}-{remaining[0]}-{args.attempt}'
    session.mkdir()
    save(session/'assigned.json', remaining)
    need(configure(session) == prior()['stack'] and verify_assets() == 124, 'runtime or resources changed')
    path = base.gate.NATIVE.entry
    with base.sim.exclusive_device(args.gpu) as egl, \
            base.sim.policy_worker(path, args.worker_python, args.dependencies) as client:
        base.gate.handshake(client.info, path.read_bytes(), base.gate.NATIVE)
        client.smoke_check()
        need(exclusive(client, args.gpu), 'device activity during warmup')
        profile = policy_profile(client)
        save(session/'synthetic.json', profile)
        print('PROFILE', sha(encode(profile)), flush=True)
        if args.profile_only:
            return
        need(args.pin == sha(encode(profile)), 'unregistered hardware response; no physical dispatch')
        for i in remaining:
            need(exclusive(client, args.gpu), 'device no longer exclusive')
            run_one(plan, proof, i, root, client, egl)
            isolated = exclusive(client, args.gpu)
            save(root/plan['jobs'][i]['key']/'layer.json', dict(slot=i, layer=args.layer, profile=args.pin,
                                                               exclusive_at_end=isolated))
            need(isolated, 'device no longer exclusive; keep receipt and stop')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--gpu', type=int, required=True)
    p.add_argument('--worker-python', type=Path, required=True)
    p.add_argument('--dependencies', required=True)
    p.add_argument('--shard', type=int, choices=range(SHARDS), required=True)
    p.add_argument('--layer', choices=('alternate', 'reference'), required=True)
    p.add_argument('--attempt', type=int, required=True)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument('--profile-only', action='store_true')
    m.add_argument('--pin')
    run(p.parse_args())
