"""Organizer only. No policy, rendering, task selection, retry or authorization here."""
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blocks470 as b
from blocks470 import a, g, host, run, rt, sha, read, save, digest, source, canonical, need, np

PLAN = '4c24caaea96ecc1b401d221b61c822b72614c769f2a45906cfd37107d8c7d055'


def admission(store):
    plan, tapes = b.build(store)
    need(digest(plan)==PLAN and canonical(plan)==canonical(read(b.HERE/'plan.json')), 'not the frozen treatments')
    scene, rows = b.verify(plan)
    return plan, tapes, scene, rows


def extra(key):
    return [digest([kind,key]) for kind in ('world-reset','replay')]


def fresh(roots, keys):
    need(len(set(keys))==len(keys) and len(set(roots))==len(roots)>0 and
         all(r.is_dir() and r.is_absolute() and r.resolve()==r and not r.is_relative_to(g.ROOT) for r in roots)
         and not any(os.path.lexists(r/k) for r in roots for k in ['STOP',*keys]), 'spent, stopped or unknown')


def all_keys(plan):
    return ['batch-'+PLAN, *[x for k in plan['unique_treatments'] for x in [k,*extra(k)]]]


def collect(store, plan, tapes, scene, rows):
    units = []
    for entry in plan['entries']:
        row = rows[entry['index']]
        key = entry['key']
        reset, replay = extra(key)
        f = store/key
        need(f.resolve(strict=True)==f and read(f/'issued.spent')==key and read(f/'treatment.json')==entry and
             read(store/reset/'owner')==read(store/replay/'owner')==key and
             sha((f/'input.bddl').read_bytes())==row[1]['bddl'], 'assignment mismatch')
        raw = (f/'applied.bin').read_bytes()
        need(raw==tapes[key]==(f/'sent.bin').read_bytes(), 'physical delivery changed')
        received = np.frombuffer(raw, '<f4').reshape(280,7)
        c = entry['change']
        need(b.channel.verify(g.bytes_in(store, scene, row), received, row[2], c['mode'])==c, 'codec mismatch')
        unit = read(f/'measured.json')
        need(read(f/'replay.spent')==a.run.token(unit), 'replay input mismatch')
        unit['replay'] = read(f/'verified.json')
        b.check_unit(entry, row, unit)
        primary, check = read(f/'pids.json')
        need(primary>0 and check>0 and primary!=check, 'replay process')
        units.append(unit)
    return dict(plan=PLAN, units=units)


def issue(roots, grant, guard):
    store = roots[0]
    plan, tapes, scene, rows = admission(store)
    need(grant['plan']==PLAN and grant['runner']==source(Path(__file__)) and
         grant['worker']==host.sim.locked(), 'wrong organizer release')
    guard()
    run.resources(store)
    fresh(roots, all_keys(plan))
    batch = rt.rt.reserve(store, 'batch-'+PLAN)
    save(batch/'launch.spent', grant)
    host.configure(batch)
    opts = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=host.sim.initialize,
                initargs=(batch, host.sim.locked()))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as separate:
        for index, entry in enumerate(plan['entries']):
            row = rows[entry['index']]
            key = entry['key']
            reset, replay = extra(key)
            job = dict(row[1], key=key)
            host.capacity(store, guard)
            fresh(roots, [key,reset,replay])
            f = rt.rt.reserve(store, key)
            save(f/'issued.spent', key)
            save(f/'treatment.json', entry)
            rt.physical.put(f/'sent.bin', tapes[key])
            save(rt.rt.reserve(store, reset)/'owner', key)
            print('reserved', index+1, entry['model'], entry['role'], entry['change']['mode'], flush=True)
            guard()
            pid, u = primary.submit(rt.invoke, plan['host'], run.apply, f, scene, job, entry,
                                    plan['stack']).result(timeout=220)
            save(f/'measured.json', u)
            need(u['motion']['start']==plan['start'] and (f/'applied.bin').read_bytes()==tapes[key], 'drift')
            token = a.run.token(u)
            host.capacity(store, guard)
            fresh(roots, [replay])
            save(rt.rt.reserve(store, replay)/'owner', key)
            save(f/'replay.spent', token)
            guard()
            other, v = separate.submit(rt.invoke, plan['host'], rt.replay, f, scene, job, 10,
                                       token).result(timeout=220)
            need(pid!=other and os.getpid() not in (pid,other), 'same process')
            save(f/'pids.json', [pid,other])
            save(f/'verified.json', v)
            b.check_unit(entry, row, dict(u, replay=v))
            print('verified', index+1, flush=True)
    guard()
    result = collect(store, plan, tapes, scene, rows)
    save(batch/'evidence.json', result)
    return digest(result)
