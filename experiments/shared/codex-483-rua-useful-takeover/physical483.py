"""Organizer-only partial corrections. Use the pinned 476 worker, store and key space."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan483 as reg
from plan483 import HERE, base, budget, need, digest, read, save, sha
import physical476 as old
from physical476 import rt, vacant, put, identities


def build(store):
    prior, groups, reference = data = reg.original()
    closed = store/('batch-'+reg.ORIGINAL)
    need(read(closed/'closed.json') == dict(grant=digest(read(closed/'launch.spent')),
         seal=reg.EVIDENCE, count=64), 'missing original closure')
    upstream = base.build(store)
    need(upstream[0] == prior and old.collect(store, upstream) == reference, 'original streams changed')
    jobs, tapes = [], {}
    for pair in range(32):
        left, right = prior['jobs'][2*pair:2*pair+2]
        a, b = (upstream[2][row['key']] for row in (left, right))
        for lag in reg.DELAYS:
            tape, proof = budget.deliver(a, b, lag*budget.PERIOD)
            # Independent selection by whole-row index, not slicing the byte prefix.
            expected = b''.join((b if 146+lag <= t < 154 else a)[28*t:28*t+28] for t in range(280))
            item = reg.job(pair, left, proof)
            need(tape == expected and item['key'] not in tapes, 'duplicate or shifted patch')
            tapes[item['key']] = tape
            jobs.append(item)
    plan = dict(reg.setup(prior, reference), jobs=jobs)
    reg.verify(plan, prior, reference)
    return plan, data, tapes


def delivered(store, job, row, data, tape):
    key = job['key']
    prior, _, ref = data
    at = 2*job['pair']
    folder = store/key
    paths = [store[j['key']] for j in prior['jobs'][at:at+2]]
    fallback, proposal = [(p/'applied.bin').read_bytes() for p in paths]
    applied = (folder/'applied.bin').read_bytes()
    actual, proof = budget.deliver(fallback, proposal, job['proof']['lag']*budget.PERIOD, received=applied)
    need(proof == dict(job['proof'], receipt_checked=True) and actual == tape == (folder/'sent.bin').read_bytes()
         and sha(applied) == row['motion']['commands'], 'proposal or actuator drift')
    images = old.frames(folder, row)
    for p, anchor in zip(paths, ref['units'][at:at+2], strict=True):
        need(images == old.frames(p, anchor), 'unmatched physical exposure')
        base.pair_check(anchor, row)
    stop = proof['first']
    need(row['motion']['signals'][:stop] == ref['units'][at]['motion']['signals'][:stop], 'early difference')


def collect(store, admitted):
    plan, data, tapes = admitted
    units = []
    for j in plan['jobs']:
        key, reset, replay = identities(j['key'])
        folder = store/key
        need(folder.resolve(strict=True) == folder and read(folder/'issued.spent') == key and
             read(folder/'job.json') == j and read(store/reset/'owner') == read(store/replay/'owner') == key and
             sha((folder/'input.bddl').read_bytes()) == j['bddl'], 'unbound row')
        a, b = read(folder/'pids.json')
        need(a != b and min(a, b) > 0, 'not independent')
        row = read(folder/'measured.json')
        need(digest(row['motion']) == read(folder/'replay.spent'), 'wrong replay')
        row.update(read(folder/'verified.json'))
        delivered(store, j, row, data, tapes[key])
        units.append(row)
    result = dict(plan=digest(plan), units=units)
    reg.verify_table(plan, result, data)
    return result


def issue(roots, grant, guard, admitted):
    plan, data, tapes = admitted
    store = roots[0]
    need(grant['plan'] == digest(plan) and read(HERE/'plan.json') == plan and
         grant['worker'] == rt.sim.locked(), 'wrong release')
    rt.sim.profile()
    guard()
    vacant(roots, base.keys(plan))
    root = rt.reserve(store, 'batch-'+digest(plan))
    save(root/'launch.spent', grant)
    lane = old.control.Lane(store, root, plan)
    try:
        for n, j in enumerate(plan['jobs'], 1):
            key, reset, replay = identities(j['key'])
            screen = data[1][j['index']]['screens'][0]
            primary = lane.admit('primary')
            guard()
            vacant(roots, [key, reset, replay])
            folder = rt.reserve(store, key)
            save(folder/'issued.spent', key)
            save(folder/'job.json', j)
            put(folder/'sent.bin', tapes[key])
            save(rt.reserve(store, reset)/'owner', key)
            print('reserved', n, flush=True)
            args = (rt.once, plan['host'], old.run_one, folder, j, screen)
            pid, u = primary.submit(*args, None).result(timeout=240)
            save(folder/'measured.json', u)
            delivered(store, j, u, data, tapes[key])
            verifier = lane.admit('verifier')
            guard()
            vacant(roots, [replay])
            save(rt.reserve(store, replay)/'owner', key)
            token = digest(u['motion'])
            save(folder/'replay.spent', token)
            other, v = verifier.submit(*args, token).result(timeout=240)
            need(pid != other, 'shared process')
            save(folder/'pids.json', [pid, other])
            save(folder/'verified.json', v)
            reg.match(j, dict(u, **v), data)
            print('verified', n, flush=True)
    finally:
        lane.close()
    doc = collect(store, admitted)
    seal = digest(doc)
    save(root/'closed.json', dict(grant=digest(grant), seal=seal, count=len(doc['units'])))
    return seal
