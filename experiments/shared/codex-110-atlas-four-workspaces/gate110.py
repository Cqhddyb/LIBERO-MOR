"""Codex 110. Freeze all candidates, audit Linux handovers and pin the dispatch subset."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT/'scripts'))
import vla_diag_atlas_admission as admission
from bank_audit import HERE as ATLAS, bank, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import native_table as base
import sightlines

SCREEN = '11df41c2eb6cf99d16225da8e29eeaa61a6c4bc6cbd6579fce5fabf9f63da41d'
ASSETS = '60b83722610bdb991f6a361db0b804611f617543ccea456c4dd3f9224a9baf85'
GOALS = ('ap', 'ar', 'bp', 'br')


def read(path, pin=None):
    raw = path.read_bytes().replace(b'\r\n', b'\n')
    need(pin is None or sha(raw) == pin, 'receipt changed: '+path.name)
    doc = json.loads(raw)
    need(encode(doc)+b'\n' == raw, 'noncanonical '+path.name)
    return doc


def verify_assets():
    root = (ROOT/'libero/libero/assets').resolve(strict=True)
    names = read(HERE/'assets.json', ASSETS)
    for name, digest in names.items():
        file = root/name
        need(file.resolve(strict=True) == file and file.is_relative_to(root) and sha(file.read_bytes()) == digest,
             'asset mismatch: '+name)
    return len(names)


def schedule():
    source = read(ATLAS/'sightlines.json', SCREEN)
    need(encode(sightlines.report(source['rows'], sightlines.roster()[1])) == encode(source), 'bad screen')
    previous = base.locked()
    jobs = []
    for scene in bank.SCENES.values():
        a, b = bank.TARGETS.index(scene.a), bank.TARGETS.index(scene.b)
        if a % 2 or b != a+1:
            continue
        i = min(source['summary']['screened_indices'][scene.id])
        for goal in GOALS:
            t = base.sim.Trial(scene.id, i, goal)
            key = t.key(budget=base.TICKS, **previous['identity'])
            reuse = key in previous['keys']
            need(reuse == (scene.id == base.sim.SCENE.id and i == 0), 'unexpected overlap')
            jobs.append(dict(slot=len(jobs), key=key, scene=scene.id, init=i, goal=goal, reuse=reuse))
    need(len(jobs) == len({j['key'] for j in jobs}) == 80 and sum(j['reuse'] for j in jobs) == 4,
         'wrong graph roster')
    return dict(protocol='atlas-four-workspaces-110-v1', screen=SCREEN, assets=ASSETS, previous=base.SCHEDULE,
                budget=base.TICKS, identity=previous['identity'], horizon=previous['horizon'], jobs=jobs)


def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan) == encode(schedule()), 'candidate roster drift')
    return plan


def graphs(plan):
    return [(bank.SCENES[j['scene']], j['init'], j['reuse']) for j in plan['jobs'] if j['goal'] == 'ap']


def report(plan, rows):
    failed = {}
    archive = base.camera()
    for (scene, i, reuse), proof in zip(graphs(plan), rows, strict=True):
        if reuse:
            need(all(encode(proof[k]) == encode(archive[k][i]) for k in ('cpu', 'gpu')), 'old proof changed')
        why = admission.reasons(scene, i, proof)
        if why:
            failed[scene.id] = why
    slots = [j['slot'] for j in plan['jobs'] if j['scene'] not in failed and not j['reuse']]
    return dict(plan=sha(encode(plan)), paired_goals=list(admission.camera.GOALS), rows=rows, rejected=failed,
                new_slots=slots, reused_slots=[j['slot'] for j in plan['jobs'] if j['reuse'] and j['scene'] not in failed])


def measure(args):
    plan = locked()
    archive = base.camera()
    print('ASSETS', verify_assets(), flush=True)
    root = (args.cpu or args.render).resolve()
    if args.cpu:
        root.mkdir(parents=True)
        need(configure(root) == prior()['stack'], 'simulator mismatch')
        rows = []
        for k, (scene, i, reuse) in enumerate(graphs(plan)):
            cpu = archive['cpu'][i] if reuse else admission.measure_cpu(scene, i, root/'cpu'/str(k))
            rows.append(cpu)
            save(root/f'cpu-{k}.json', cpu)
            print('CPU', k, scene.id, admission.cpu_reasons(scene, i, cpu), flush=True)
        save(root/'cpu.json', rows)
        return
    cpu = read(root/'cpu.json')
    os.environ['LIBERO_CONFIG_PATH'] = str(root/'config')
    rows = []
    with admission.camera.exclusive_device(args.gpu) as egl:
        for k, ((scene, i, reuse), pair) in enumerate(zip(graphs(plan), cpu, strict=True)):
            need(encode(pair) == encode(read(root/f'cpu-{k}.json')), 'CPU record drift')
            gpu = archive['gpu'][i] if reuse else admission.measure_gpu(scene, i, root/'egl'/str(k), egl)
            proof = dict(start_id=scene.start(i)['start_id'], cpu=pair, gpu=gpu)
            save(root/f'proof-{k}.json', proof)
            print('EGL', k, scene.id, admission.reasons(scene, i, proof), flush=True)
            rows.append(proof)
    doc = report(plan, rows)
    save(root/'admission.json', doc)
    print('new', len(doc['new_slots']), 'excluded', doc['rejected'])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    m = p.add_mutually_exclusive_group(required=True)
    for name in ('freeze', 'cpu', 'render', 'verify'):
        m.add_argument('--'+name, type=Path)
    p.add_argument('--gpu', type=int)
    args = p.parse_args()
    if args.freeze:
        save(args.freeze, schedule())
        print(sha(encode(locked())))
    elif args.verify:
        doc = read(args.verify)
        need(encode(report(locked(), doc['rows'])) == encode(doc), 'gate mismatch')
        print(sha(encode(doc)), len(doc['new_slots']), doc['reused_slots'], doc['rejected'])
    else:
        measure(args)
