"""Organizer only. Single-use, fixed control tapes. No inference, feedback or image rendering."""
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import deadline472 as b
from deadline472 import HERE, clock, need, digest, canonical, source, read, save, sha
sys.path.insert(0,str(b.OLD))
from run470 import a, run, rt, host, fresh, extra

PLAN = '4b81d659d6943e424a3d32a1f3c9be9d9729758481c750a557a69ca7765f4c99'


def admission(store):
    plan, tapes, cells = b.build(store)
    need(digest(plan)==PLAN and canonical(read(HERE/'plan.json'))==canonical(plan), 'unknown plan')
    return plan, tapes, cells


def all_keys(plan):
    return ['batch-'+PLAN, *[x for k in plan['unique_treatments'] for x in [k,*extra(k)]]]


def check_unit(entry, cell, unit):
    row, _, _, refs = cell
    h = row['end']
    ref = refs[entry['arm']]
    motion, blocks, proof = unit['motion'], unit['blocks'], unit['replay']
    need(set(unit)=={'motion','blocks','replay','elapsed_ns'} and
         set(motion)=={'commands','key','start','signals','sim_us','delivered','states','raw'} and
         motion['commands']==entry['change']['commands'] and motion['key']==entry['key'] and
         motion['start']==entry['start'] and motion['sim_us']==14_000_000 and
         len(motion['signals'])==280 and len(blocks)==28 and
         motion['delivered']==[part['applied'] for part in blocks] and digest(motion['delivered'])==entry['blocks']
         and all(set(part)=={'axes','grip','applied','contacts','state'} and all(b.v.valid(v) for v in part.values())
                 for part in blocks) and all(b.v.valid(motion[k]) for k in ('raw','states')) and
         0<unit['elapsed_ns']<b.v.task.WALL_NS and 0<proof['replay_ns']<b.v.task.WALL_NS and
         proof['replayed']==digest(motion) and proof['attested']==digest([digest(motion),blocks]), 'bad physical receipt')
    need(motion['signals'][:h]==ref['record']['signals'][:h] and blocks[:h//10]==ref['blocks'][:h//10],
         'prefix before handoff does not match')
    b.host.judge(motion['signals'],row['role'])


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
    for rec in plan['records']:
        cell = cells[rec['cell']]
        row = cell[0]
        tapes_in = b.private_pair(store,cell,rt)
        proof = clock.pair(*tapes_in,row['end'],row['roundtrip_ns'],rec['schedule']['mode'],
                           received=[received[k] for k in rec['keys']])
        need(proof==dict(rec['schedule'],preview=False), 'effective schedule mismatch')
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
