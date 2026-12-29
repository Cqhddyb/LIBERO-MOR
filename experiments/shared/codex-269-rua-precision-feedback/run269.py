"""Trusted, headless fixed-request arm. Old sessions are read-only and never executed."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import gc
import os
from pathlib import Path
import re
import subprocess
import sys

import numpy as np
from plan269 import (ARMS, HERE, b, compare_wires, controls, encode, locked, need,
                     old, pin, run, skill)

PLAN = '7f529241615576bd20f492743e84fa0ab52f5de1e488289c69ff9f3eb1039784'
BANK = 'e86e616fd050e6a4143fef87594d0ef09fb894d1c8501f1cbda4cb1f30856bb4'
PHASES = {'pilot': range(1), 'rest': range(1, 20)}


def order(phase, pilot=None):
    rows, stamp = locked()
    need(stamp == PLAN and phase in PHASES and
         (pilot is None if phase == 'pilot' else isinstance(pilot, str) and re.fullmatch('[a-f0-9]{64}', pilot)),
         'missing or unexpected pilot')
    keys = [rows[k]['key'] for g in PHASES[phase] for k in group(g)]
    return dict(phase=phase, plan=stamp, keys=keys, pilot=pilot)


def group(g):
    need(type(g) is int and 0 <= g < 20, 'unknown quartet')
    return range(8*g, 8*g + 8)


def array(path):
    need(path.is_file() and path.resolve(strict=True) == path and path.stat().st_uid == os.getuid(),
         'unexpected array source')
    return np.load(path, allow_pickle=False)


def transmission(bank, sessions, k):
    row = locked()[0][k]
    i, side = divmod(k, 2)
    j, m = b.reference()[0][i], ARMS[side]
    root = sessions / f'{m}-{i//4}' / str(i)
    original = array(bank / f'tree{i//4}' / j['key'] / 'requests.npy')
    active, sent = (array(root / name) for name in ('servo.npy', 'wire.npy'))
    need(original.shape == (280, 7) and run.command_hash(original) == run.original(i)['requested'],
         'unverified original request stream')
    old.verify_streams(j, controls()[m][i], m, active, sent)
    wire = run.transport(original, m)
    applied = np.stack([run.live.actuate(u, t, j['fault']) for t, u in enumerate(wire, 1)])
    check = dict(i=i, mode=m, requested=run.command_hash(wire), applied=run.command_hash(applied),
                 **compare_wires(original, wire, active, sent, m))
    need(encode(check) == encode(row['proof']), 'readback or gripper drift')
    return wire


def preflight(bank, sessions):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and locked()[1] == PLAN, 'not headless or not registered')
    skill.verify_files(True)
    skill.jaw.verify_robot()
    need(b.audit(bank, True) == skill.read(bank / 'complete.json', BANK), 'original bank drift')
    old.verify_run(sessions)
    for k in range(160):
        transmission(bank, sessions, k)
    print('INPUTS', PLAN, 80, 160, flush=True)


def validate(k, row):
    i, spec = k//2, locked()[0][k]
    ref, p, proof = run.original(i), row['physical'], spec['proof']
    need(set(row) == {'key', 'physical', 'replay'} and row['key'] == spec['key'] and pin(p) == row['replay']
         and set(p) == set(ref) and p['requested'] == proof['requested'] and p['applied'] == proof['applied']
         and p['changed'] == ref['changed'] and p['grip_blocks'] == ref['grip_blocks']
         and p['openings'][0] == ref['openings'][0] and len(p['openings']) == 4
         and all(0 <= x <= 1 for x in p['openings']) and set(p['prefixes']) == {'140', '220', '240'},
         'wrong arm, fault, reset, command or replay')
    target = run.live.bank.inst(skill.SCENE.assignments(b.reference()[0][i]['route'])[0][0])
    need(type(p['mask']) is int and 0 <= p['mask'] < 4 and (p['mask'] == 3) == (target in p['held']),
         'inconsistent fingers at hand-back')
    old.events(i, p)


def measure(folder, k, wire):
    i = k // 2
    j = b.reference()[0][i]
    trial = skill.trial(j['init'], j['route'])
    env = run.pc.smoke.handover_from(trial, folder, None, run.room.PROOF)
    try:
        detail, openings, sent = run.sim.simulate(j, env, folder, wire)
        need(sent.tobytes() == wire.tobytes(), 'unexpected request drift')
        return run.project(j, detail, openings)
    finally:
        env.close()
        del env
        gc.collect()


def inspect(root, k):
    spec = locked()[0][k]
    folder = root / spec['key']
    row = skill.read(folder / 'receipt.json')
    need(skill.read(folder / 'assigned.json') == spec and skill.read(folder / 'primary.json') == row['physical']
         and skill.read(folder / 'replay.json') == row['replay'] and (folder / 'replaying').is_dir()
         and run.command_hash(array(folder / 'wire.npy')) == spec['proof']['requested'], 'missing original')
    validate(k, row)
    return row


def batch(root, bank, sessions, grant, g, replay):
    need(g in PHASES[grant['phase']] and skill.read(root / 'grant.json') == grant, 'foreign phase or group')
    scope = root / (('check-' if replay else 'record-') + str(g))
    scope.mkdir()
    need(skill.configure(scope) == skill.prior()['stack'], 'stack mismatch')
    skill.verify_files(True)
    skill.jaw.verify_robot()
    for k in group(g):
        spec = locked()[0][k]
        folder = root / spec['key']
        wire = transmission(bank, sessions, k)
        if not replay:
            folder.mkdir()
            skill.save(folder / 'assigned.json', spec)
            job = b.reference()[0][k // 2]
            skill.admission.task_file(skill.SCENE, job['init'], job['route'], folder)
            with (folder / 'wire.npy').open('xb') as stream:
                np.save(stream, wire, allow_pickle=False)
            primary = measure(folder, k, wire)
            validate(k, dict(key=spec['key'], physical=primary, replay=pin(primary)))
            skill.save(folder / 'primary.json', primary)
        else:
            stored = array(folder / 'wire.npy')
            need(skill.read(folder / 'assigned.json') == spec and stored.dtype == wire.dtype
                 and stored.shape == wire.shape and stored.tobytes() == wire.tobytes(), 'wrong wire or lease')
            (folder / 'replaying').mkdir()
            result = measure(folder, k, stored)
            need(encode(result) == encode(skill.read(folder / 'primary.json')), 'state or event mismatch')
            skill.save(folder / 'replay.json', pin(result))
            skill.save(folder / 'receipt.json', dict(key=spec['key'], physical=result, replay=pin(result)))
            inspect(root, k)
    print('CHECKED' if replay else 'RECORDED', g, flush=True)


def collect(root, grant):
    need(skill.read(root / 'grant.json') == grant, 'changed assignment')
    rows = [inspect(root, k) for g in PHASES[grant['phase']] for k in group(g)]
    need([r['key'] for r in rows] == grant['keys'], 'incomplete batch')
    return dict(grant=pin(grant), rows=rows)


def finished(root, grant):
    doc = collect(root, grant)
    need(encode(doc) == encode(skill.read(root / 'receipts.json')) and
         skill.read(root / 'complete.json') == pin(doc), 'unsealed receipt')
    return doc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['preflight', 'start', 'inspect', 'record', 'replay'])
    for n in ('bank', 'sessions', 'out'):
        parser.add_argument('--' + n, required=True, type=Path)
    parser.add_argument('--phase', choices=list(PHASES))
    parser.add_argument('--pilot')
    parser.add_argument('--permit')
    parser.add_argument('--group', type=int)
    args = parser.parse_args()
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'CPU only')
    for root in (args.bank, args.sessions):
        need(root == root.resolve(strict=True) and root.stat().st_uid == os.getuid()
             and not root.is_relative_to(args.out) and not args.out.is_relative_to(root), 'unsafe root')
    need(args.out.resolve() == args.out, 'unexpected output path')
    if args.action == 'preflight':
        need(not args.out.exists(), 'output already in use')
        return preflight(args.bank, args.sessions)
    grant = order(args.phase, args.pilot)
    need(args.permit == pin(grant), 'wrong ticket group')
    root = args.out / args.phase
    if args.action in ('record', 'replay'):
        return batch(root, args.bank, args.sessions, grant, args.group, args.action == 'replay')
    need(args.group is None, 'no manual group selection')
    if args.phase == 'rest':
        need(pin(finished(args.out / 'pilot', order('pilot'))) == args.pilot, 'pilot not verified')
    if args.action == 'inspect':
        return print('SEALED', pin(finished(root, grant)), flush=True)
    preflight(args.bank, args.sessions)
    if args.phase == 'pilot':
        args.out.mkdir()
    root.mkdir()
    skill.save(root / 'grant.json', grant)

    def pair(g):
        for what in ('record', 'replay'):
            subprocess.run([sys.executable, '-B', str(Path(__file__).resolve()), what,
                            *sys.argv[2:], '--group', str(g)], check=True, timeout=300)

    # Wait for a whole wave before issuing the next; a failed group stops subsequent waves.
    groups = list(PHASES[args.phase])
    with ThreadPoolExecutor(4) as pool:
        for start in range(0, len(groups), 4):
            list(pool.map(pair, groups[start:start+4]))
    doc = collect(root, grant)
    skill.save(root / 'receipts.json', doc)
    skill.save(root / 'complete.json', pin(doc))
    print('SEALED', pin(finished(root, grant)), flush=True)


if __name__ == '__main__':
    main()
