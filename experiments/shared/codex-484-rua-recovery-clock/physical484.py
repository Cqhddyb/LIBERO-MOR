"""Single-use local extension. Only new commands; never replay the reference panel."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan484 as reg
from plan484 import base, need, read, save, digest, budget, old
import physical476 as primary
from physical476 import rt, put, vacant, identities
from receive483 import confirm


def synthesize(left, right, lag):
    need(type(lag) is int and lag in reg.SLOTS, 'slot not in extension')
    tape, proof = budget.deliver(left, right, lag*budget.PERIOD)
    # Whole command rows, independently of the scheduler's byte splice.
    expected = b''.join((right if 146+lag <= t < 154 else left)[28*t:28*t+28] for t in range(280))
    need(tape == expected, 'time shift or length error')
    return tape, proof


def build(store):
    inputs = reg.prior()
    roster, _, endpoints = inputs[0]
    root = store/('batch-'+old.ORIGINAL)
    need(read(root/'closed.json') == dict(grant=digest(read(root/'launch.spent')), seal=old.EVIDENCE, count=64),
         'original closure missing')
    upstream = base.build(store)
    need(upstream[0] == roster and primary.collect(store, upstream) == endpoints, 'originals changed')
    jobs, tapes = [], {}
    for i in range(32):
        left, right = roster['jobs'][2*i:2*i+2]
        a, b = (upstream[2][e['key']] for e in (left, right))
        for d in reg.SLOTS:
            tape, proof = synthesize(a, b, d)
            row = old.job(i, left, proof)
            need(row['key'] not in tapes, 'repeated input')
            tapes[row['key']] = tape
            jobs.append(row)
    plan = dict(reg.header(inputs), jobs=jobs)
    reg.verify(plan, inputs)
    return plan, inputs, tapes


def collect(store, admitted):
    plan, inputs, tapes = admitted
    rows = []
    for j in plan['jobs']:
        key, _, replay = identities(j['key'])
        folder = store/key
        u = read(folder/'measured.json')
        confirm(store, j, u, inputs[0], tapes[key])
        a, b = read(folder/'pids.json')
        need(type(a) is type(b) is int and a != b and min(a, b) > 0 and read(store/replay/'owner') == key and
             read(folder/'replay.spent') == digest(u['motion']), 'unbound or non-independent replay')
        receipt = read(folder/'verified.json')
        need(set(receipt) == {'replayed','replay_ns'}, 'unexpected verifier payload')
        rows.append(dict(u, **receipt))
    table = dict(plan=digest(plan), units=rows)
    reg.check_table(plan, table, inputs)
    return table


def issue(roots, grant, guard, admitted):
    plan, inputs, tapes = admitted
    data, store = inputs[0], roots[0]
    need(grant['plan'] == digest(plan) and read(reg.HERE/'plan.json') == plan and
         grant['worker'] == rt.sim.locked(), 'wrong grant')
    rt.sim.profile()
    guard()
    vacant(roots, base.keys(plan))
    batch = rt.reserve(store, 'batch-'+digest(plan))
    save(batch/'launch.spent', grant)
    lane = primary.control.Lane(store, batch, plan)
    try:
        for n, j in enumerate(plan['jobs'], 1):
            key, reset, replay = identities(j['key'])
            screen = data[1][j['index']]['screens'][0]
            writer = lane.admit('primary')
            guard()
            vacant(roots, [key, reset, replay])
            folder = rt.reserve(store, key)
            save(folder/'issued.spent', key)
            save(folder/'job.json', j)
            put(folder/'sent.bin', tapes[key])
            save(rt.reserve(store, reset)/'owner', key)
            print('reserved', n, flush=True)
            args = (rt.once, plan['host'], primary.run_one, folder, j, screen)
            pid, u = writer.submit(*args, None).result(timeout=240)
            save(folder/'measured.json', u)
            confirm(store, j, u, data, tapes[key])
            verifier = lane.admit('verifier')
            guard()
            vacant(roots, [replay])
            save(rt.reserve(store, replay)/'owner', key)
            token = digest(u['motion'])
            save(folder/'replay.spent', token)
            other, receipt = verifier.submit(*args, token).result(timeout=240)
            need(pid != other and set(receipt) == {'replayed','replay_ns'}, 'replay binding error')
            save(folder/'pids.json', [pid, other])
            save(folder/'verified.json', receipt)
            old.match(j, dict(u, **receipt), data)
            print('verified', n, flush=True)
    finally:
        lane.close()
    table = collect(store, admitted)
    seal = digest(table)
    save(batch/'closed.json', dict(grant=digest(grant), seal=seal, count=len(table['units'])))
    return seal
