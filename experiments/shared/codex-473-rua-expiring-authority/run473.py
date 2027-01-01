"""Organizer only. Single-use, fixed control tapes. No inference, feedback or image rendering."""
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import schedule473 as b
from schedule473 import HERE, need, digest, canonical, source, read, save, sha
from run472 import a, run, rt, host, fresh, extra, check_unit

PLAN = '82bf51cd34e55f58d2d83039b12ae3c061775ea583c5a8b65aea42d72e12520d'


def admission(store):
    plan, tapes, cells = b.build(store)
    need(digest(plan)==PLAN and canonical(read(HERE/'plan.json'))==canonical(plan), 'unknown plan')
    return plan, tapes, cells


def all_keys(plan):
    return ['batch-'+PLAN, *[x for k in plan['unique_treatments'] for x in [k,*extra(k)]]]


def collect(store, plan, tapes, cells):
    need(digest(plan)==PLAN==digest(read(HERE/'plan.json')), 'plan mismatch')
    b.verify(plan,cells)
    units, received = [], {}
    for entry in plan['entries']:
        cell = cells[entry['cell']]
        job = cell[2][entry['arm']]
        k = entry['key']
        reset, replay = extra(k)
        f = store/k
        need(f.resolve(strict=True)==f and read(f/'issued.spent')==k and read(f/'treatment.json')==entry and
             read(store/reset/'owner')==read(store/replay/'owner')==k and
             sha((f/'input.bddl').read_bytes())==job['bddl'], 'assignment mismatch')
        raw = (f/'applied.bin').read_bytes()
        need(raw==tapes[k]==(f/'sent.bin').read_bytes() and sha(raw)==entry['change']['commands'], 'physical delivery changed')
        received[k] = raw
        unit = read(f/'measured.json')
        need(read(f/'replay.spent')==a.run.token(unit), 'replay input mismatch')
        unit['replay'] = read(f/'verified.json')
        check_unit(entry,cell,unit)
        for q,block in enumerate(unit['blocks']):
            data = raw[q*280:(q+1)*280]
            need(block['applied']==sha(data) and block['axes']==sha(b''.join(data[i:i+24] for i in range(0,280,28)))
                 and block['grip']==sha(b''.join(data[i:i+4] for i in range(24,280,28))), 'channel drift')
        primary, other = read(f/'pids.json')
        need(primary>0 and other>0 and primary!=other, 'same replay process')
        units.append(unit)
    sources = list(b.inputs(store,cells,rt))
    for key,(n,j) in b.existing(cells).items():
        received[key] = sources[n][j]
    for rec in plan['records']:
        i = rec['cell']
        s = rec['schedule']
        args = b.arguments(sources[i],cells[i][0],s['policy'],s['mode'])
        proof = b.slot.audit(*args,received=[received[k] for k in rec['keys']])
        need(proof==dict(s,preview=False), 'effective schedule mismatch')
    return dict(plan=PLAN, units=units)


def issue(roots, grant, guard, admitted):
    store = roots[0]
    plan, tapes, cells = admitted
    need(grant['plan']==PLAN==digest(plan) and grant['runner']==source(Path(__file__)) and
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
            cell = cells[entry['cell']]
            _, scene, jobs, _ = cell
            key = entry['key']
            reset, replay = extra(key)
            job = dict(jobs[entry['arm']], key=key)
            host.capacity(store, guard)
            fresh(roots, [key,reset,replay])
            need(sha(tapes[key])==entry['change']['commands'], 'input drift')
            f = rt.rt.reserve(store, key)
            save(f/'issued.spent', key)
            save(f/'treatment.json', entry)
            rt.physical.put(f/'sent.bin', tapes[key])
            save(rt.rt.reserve(store, reset)/'owner', key)
            print('reserved', index+1, flush=True)
            guard()
            pid, u = primary.submit(rt.invoke, plan['host'], run.apply, f, scene, job, entry,
                                    plan['stack']).result(timeout=220)
            save(f/'measured.json', u)
            need(u['motion']['start']==entry['start'] and (f/'applied.bin').read_bytes()==tapes[key], 'drift')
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
            check_unit(entry,cell,dict(u,replay=v))
            print('verified', index+1, flush=True)
    guard()
    result = collect(store,plan,tapes,cells)
    save(batch/'evidence.json',result)
    return digest(result)
