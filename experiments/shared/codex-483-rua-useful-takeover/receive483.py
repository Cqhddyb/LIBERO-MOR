"""Read back the original measurement. Never repeat its actuation, even on failure.

The original primary returned and exited before the replay was issued. Only the
initializer directory, not a primary/replay PID pair, exists for that primary.
Use a separate disclosure for this case. Nothing writes a retrospective PID pair.
"""
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from physical483 import rt, old, put, vacant, identities, reg, base, read, save, sha, digest, need, budget


def anchors(store, prior, pair):
    return [store / j['key'] for j in prior['jobs'][2*pair:2*pair+2]]


def confirm(store, job, row, data, tape):
    plan, groups, doc = data
    k, reset, _ = identities(job['key'])
    f = store/k
    need(f.resolve(strict=True) == f and read(f/'issued.spent') == k and read(f/'job.json') == job and
         read(store/reset/'owner') == k and sha((f/'input.bddl').read_bytes()) == job['bddl'], 'different issue')
    m = row['motion']
    need(set(row) == {'motion', 'wall_ns', 'camera_ns', 'views', 'screen', 'prefix_states'} and
         m['key'] == k and m['start'] == job['start'] and m['sim_us'] == 14_000_000 and len(m['signals']) == 280 and
         all(reg.valid(m[name]) for name in ('raw','commands','states')) and
         0 < row['camera_ns'] < row['wall_ns'] < base.task.WALL_NS and
         row['screen'] == digest(groups[job['index']]['screens'][0]), 'not a complete measurement')
    paths = anchors(store, plan, job['pair'])
    left, right = [(p/'applied.bin').read_bytes() for p in paths]
    arrived = (f/'applied.bin').read_bytes()
    actual, proof = budget.deliver(left, right, job['proof']['lag']*budget.PERIOD, received=arrived)
    need(proof == dict(job['proof'], receipt_checked=True) and actual == tape == (f/'sent.bin').read_bytes()
         and sha(arrived) == m['commands'], 'proposal or actuator drift')
    at = 2*job['pair']
    images = old.frames(f, row)
    for p, anchor in zip(paths, doc['units'][at:at+2], strict=True):
        need(images == old.frames(p, anchor), 'unmatched physical exposure')
        base.pair_check(anchor, row)
    stop = proof['first']
    need(m['signals'][:stop] == doc['units'][at]['motion']['signals'][:stop], 'early difference')


def initial(store, admitted):
    plan, data, tapes = admitted
    first = plan['jobs'][0]
    path = store/first['key']
    measured = read(path/'measured.json')
    confirm(store, first, measured, data, tapes[first['key']])
    return measured


def frontier(roots, admitted, original_grant):
    plan, _, _ = admitted
    store = roots[0]
    keys = base.keys(plan)
    root, first, reset = (store/k for k in keys[:3])
    vacant(roots, keys[3:])
    vacant(roots[1:], keys[:3])
    need(all(x.resolve(strict=True) == x and x.is_dir() for x in (root, first, reset)) and
         read(root/'launch.spent') == original_grant and {f.name for f in reset.iterdir()} == {'owner'} and
         {f.name for f in first.iterdir()} == {'issued.spent','job.json','sent.bin','input.bddl',
                                               'measured.json','applied.bin','frames.bin'}, 'unknown frontier')
    worker, = [f for f in root.iterdir() if f.name != 'launch.spent']
    need(re.fullmatch(r'worker-[1-9][0-9]*', worker.name) and worker.resolve(strict=True) == worker and
         worker.is_dir(), 'cannot establish first worker provenance')
    measured = initial(store, admitted)
    return dict(first=digest(measured), motion=digest(measured['motion']), original=digest(original_grant),
                unissued=digest(keys[3:]), initializer=digest(worker.name))


def collect(store, admitted, grant):
    plan, data, tapes = admitted
    batch = store/('batch-'+digest(plan))
    need(read(batch/'continuation'/'grant.spent') == grant and digest(read(batch/'launch.spent')) == grant['original']
         and digest(initial(store, admitted)) == grant['first'], 'first evidence changed')
    units = []
    for n, job in enumerate(plan['jobs']):
        key, _, replay = identities(job['key'])
        f = store/key
        u = read(f/'measured.json')
        confirm(store, job, u, data, tapes[key])
        token = digest(u['motion'])
        need(read(store/replay/'owner') == key and token == read(f/'replay.spent'), 'unbound verification')
        if n == 0:
            v = read(f/'verifier.json')
            need(set(v) == {'worker','original'} and v['original'] == grant['first'] and
                 token == grant['motion'] and not os.path.lexists(f/'pids.json') and
                 digest('worker-'+str(v['worker'])) != grant['initializer'] and
                 (batch/'continuation'/('worker-'+str(v['worker']))).is_dir(), 'unidentified verifier')
        else:
            a, b = read(f/'pids.json')
            need(a != b and min(a, b) > 0, 'not independent')
        u.update(read(f/'verified.json'))
        units.append(u)
    result = dict(plan=digest(plan), units=units)
    reg.verify_table(plan, result, data)
    return result


def finish(roots, grant, guard, admitted):
    plan, data, tapes = admitted
    store = roots[0]
    batch = store/('batch-'+digest(plan))
    need(grant['plan'] == digest(plan) and grant['worker'] == rt.sim.locked(), 'wrong authority')
    rt.sim.profile()
    guard()
    evidence = frontier(roots, admitted, read(batch/'launch.spent'))
    need(all(grant[k] == v for k, v in evidence.items()), 'changed frontier')
    root = rt.reserve(batch, 'continuation')
    save(root/'grant.spent', grant)
    lane = old.control.Lane(store, root, plan)
    try:
        for n, job in enumerate(plan['jobs'], 1):
            k, reset, replay = identities(job['key'])
            folder = store/k
            screen = data[1][job['index']]['screens'][0]
            args = (rt.once, plan['host'], old.run_one, folder, job, screen)
            if n == 1:
                u = initial(store, admitted)
                need(digest(u) == grant['first'], 'changed primary')
            else:
                primary = lane.admit('primary')
                guard()
                vacant(roots, [k, reset, replay])
                rt.reserve(store, k)
                save(folder/'issued.spent', k)
                save(folder/'job.json', job)
                put(folder/'sent.bin', tapes[k])
                save(rt.reserve(store, reset)/'owner', k)
                print('reserved', n, flush=True)
                pid, u = primary.submit(*args, None).result(timeout=240)
                save(folder/'measured.json', u)
                confirm(store, job, u, data, tapes[k])
            verifier = lane.admit('verifier')
            guard()
            vacant(roots, [replay])
            save(rt.reserve(store, replay)/'owner', k)
            token = digest(u['motion'])
            save(folder/'replay.spent', token)
            other, v = verifier.submit(*args, token).result(timeout=240)
            if n == 1:
                need(other > 0 and digest('worker-'+str(other)) != grant['initializer'], 'PID reused')
                save(folder/'verifier.json', dict(worker=other, original=digest(u)))
            else:
                need(pid != other, 'shared process')
                save(folder/'pids.json', [pid, other])
            save(folder/'verified.json', v)
            reg.match(job, dict(u, **v), data)
            print('verified', n, flush=True)
    finally:
        lane.close()
    table = collect(store, admitted, grant)
    seal = digest(table)
    save(root/'closed.json', dict(grant=digest(grant), seal=seal, count=len(table['units'])))
    return seal
