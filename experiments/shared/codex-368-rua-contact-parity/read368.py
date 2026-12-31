"""Pin 367 pilot 0, read projected public receipts, or join the private 358 traces."""
import argparse
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host368 as host
from host368 import HERE, N, LIMIT, ROLES, TIMES, digest, gate, need, parity, source_pin
sys.path.insert(0, str(HERE.parent/'codex-367-atlas-depth-alignment'))
import audit367 as parent
from plan367 import read, task, save, valid, locked, encode

ORDER = ((0,'direct'), (0,'hybrid'), (1,'hybrid'), (1,'direct'))
PLAN = '862c58b1c0251abb4a28585b81af4d7616afd08d97f424ac15e3d470c54a0a46'
PILOT = '35c8180271d45566e6b00c639646f256efe444adadfb1da4e5bfc3a819a7061a'


@lru_cache(None)
def donor():
    need(locked() == PLAN, 'changed source plan')
    docs, summary = parent.verify('pilot', PLAN)
    need(parent.pin(summary) == PILOT and docs[0]['index'] == 0, 'wrong pilot')
    return docs[0]


def original(j):
    return donor()['arms'][j]['motion']


def start():
    return donor()['screens'][0]['start']


def spec(j):
    job, _ = task.generate(0, j)
    assignment = dict(suite=task.VERSION, task_id=j, seed_index=job['seed'], init_state_id=0)
    return host.contract(assignment, start()['end'], original(j)['commands'])


def tape(base, j):
    import numpy as np
    origin = base/('MOR-367-pilot-'+PLAN[:12])/'0'/original(j)['key']
    data = np.load(origin/'actions.npy', allow_pickle=False)
    need(data.dtype == np.float32 and data.shape == (N,7) and np.isfinite(data).all() and abs(data).max() <= 1
         and digest(data.tobytes()) == original(j)['commands'], 'changed reference')
    return data


def key(j, side):
    return digest(['contact-parity-v1', PILOT, task.generate(0,j)[0]['request'], spec(j), side])


def schedule(wire):
    need(type(wire) is list and len(wire) == 2 and all(valid(p) for p in wire), 'invalid command chain')
    files = [host.POLICY, Path(host.__file__), Path(parity.__file__), Path(gate.__file__), Path(__file__),
             HERE/'run368.py']
    return dict(protocol='contact-parity-v1', parent=PILOT, wire=wire,
                sources={p.name:source_pin(p) for p in files}, cells=[dict(role=j, side=side, key=key(j,side),
                spec=spec(j), request=task.generate(0,j)[0]['request']) for j,side in ORDER])


def freeze(base):
    wire = [digest([digest(row.tobytes()) for row in tape(base,j)]) for j in (0,1)]
    save(HERE/'plan.json', schedule(wire))


def checked():
    plan = read(HERE/'plan.json')
    need(encode(plan) == encode(schedule(plan['wire'])), 'plan drift')
    return plan


def clocks(ns, wall):
    need(type(ns) is list and len(ns) == N and type(wall) is int and 0 < wall < LIMIT, 'clock history')
    for row in ns:
        need(type(row) is list and len(row) == len(TIMES) and all(type(t) is int and t > 0 for t in row), 'bad time')
        need(row[2] <= row[1] and row[1]+sum(row[3:]) <= row[0], 'clock mismatch')
    ts = dict(zip(TIMES, (sum(x) for x in zip(*ns, strict=True)), strict=True))
    need(ts['control'] <= wall, 'missing control cost')
    ts.update(wall=wall, residual=wall-ts['acquisition']-ts['brain']-ts['cerebellum']-ts['dispatch'])
    return ts


def projection(receipt, j, side, plan):
    need(type(receipt) is dict and set(receipt) == {'key','side','front','delivery','ns','wall','checked',
                'motion','replay','replay_ns','sim_us'}, 'receipt schema')
    ticket = key(j,side)
    need(receipt['key'] == ticket and receipt['side'] == side and receipt['sim_us'] == 14000000 and
         type(receipt['sim_us']) is int and type(receipt['replay_ns']) is int and 0 < receipt['replay_ns'] < LIMIT,
         'wrong assignment or simulation budget')
    need(receipt['motion'] == receipt['replay'] == digest(dict(original(j), key=ticket)), 'unverified motion')
    times = clocks(receipt['ns'], receipt['wall'])
    rows = receipt['delivery']
    images = receipt['front']
    need(type(images) is list and type(rows) is list and len(images) == len(rows) == N and all(map(valid,images)),
         'missing input evidence')
    for i,d in enumerate(rows):
        granted = 120 <= i < 150
        writer = 'cerebellum' if granted and side == 'hybrid' else 'brain'
        need(valid(d['packet']) and valid(d['applied']) and d['delegate'] is granted and
             d == dict(request_id=f'{ticket}:{i}', packet=d['packet'], received=dict.fromkeys(ROLES,d['packet']),
                       proposed=dict.fromkeys(ROLES,d['applied']), applied=d['applied'], delegate=granted, writer=writer),
             'bad actor or altered packet/action')
    need(digest([d['applied'] for d in rows]) == plan['wire'][j], 'wire mismatch')
    cost = {k+'_ms':math.fsum(row[TIMES.index(k)]/1e6 for row in receipt['ns'])
            for k in ('acquisition','brain','cerebellum','dispatch','control')}
    n = int(side == 'hybrid')
    tr = receipt['checked']['trace']
    recorded = dict(ticks=N, camera_reads=N, camera_hits=N, handoffs=n, handbacks=n, delegated_ticks=30*n,
                    control_ms=cost.pop('control_ms'), clock_components_ms=cost, trace=tr,
                    delivery=digest(rows), commands=original(j)['commands'])
    need(valid(tr) and encode(recorded) == encode(receipt['checked']), 'receipt drift')
    signals = original(j)['signals']
    own, swapped = [task.score(signals, start()['gap_um'], r) for r in (j,1-j)]
    return dict(role=j, side=side, first_rgb_matches_parent=images[0] == donor()['screens'][0]['rgb']['agentview'],
                target_contact_150_151=[bool(signals[i][12] & (1 << j)) for i in (149,150)],
                assigned_strict=own['strict'], swapped_strict=swapped['strict'], control_ns=times, handbacks=n,
                delegated=30*n, ticks=N, sim_us=receipt['sim_us'])


def report(doc):
    plan = checked()
    need(set(doc) == {'plan','cells'} and doc['plan'] == digest(plan) and type(doc['cells']) is list and
         len(doc['cells']) == 4, 'not the registered panel')
    cells, pairs = {}, []
    for receipt, (j,side) in zip(doc['cells'], ORDER, strict=True):
        cells[j,side] = projection(receipt,j,side,plan)
    for j in (0,1):
        a, b = [doc['cells'][ORDER.index((j,s))] for s in ('direct','hybrid')]
        changed = [i for i in range(N) if a['front'][i] != b['front'][i]]
        packets = [i for i in range(N) if a['delivery'][i]['packet'] != b['delivery'][i]['packet']]
        need(changed == packets, 'same text but inconsistent content commitments')
        pairs.append(dict(role=j, input_parity=not changed, changed_rgb_indices=changed, identical_tape=True,
                          direct=cells[j,'direct'], hybrid=cells[j,'hybrid']))
    return dict(seal=digest(doc), plan=digest(plan), pairs=pairs, scored_model_trials=0)


def private(root):
    plan = checked()
    cells, publications = {}, []
    for j,side in ORDER:
        unit = root/key(j,side)
        row = read(unit/'confirmed.json')
        projection(row,j,side,plan)
        cell = read(unit/'cell.json')
        need(cell['trace']['instance_id'] == key(j,side) and encode(cell['delivery']) == encode(row['delivery'])
             and cell['trace']['lifecycle'][0]['remaining_budget_after'] == (LIMIT-row['wall'])/1e6,
             'wrong private cell or wall')
        cells[j,side] = cell
        publications.append(row)
    for j in (0,1):
        pair = parity.compare(spec(j), digest(spec(j)), cells[j,'direct'], cells[j,'hybrid'])
        for side in ('direct','hybrid'):
            need(encode(pair[side]) == encode(publications[ORDER.index((j,side))]['checked']), 'private trace mismatch')
    doc = dict(plan=digest(plan), cells=publications)
    return doc, report(doc)


def publish(root):
    doc, card = private(root)
    need(encode(card) == encode(read(root/'complete.json')), 'run not sealed')
    with (HERE/'transport.json.gz').open('xb') as out:
        out.write(gzip.compress(encode(doc)+b'\n',mtime=0))
    save(HERE/'report.json',card)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze', type=Path)
    mode.add_argument('--plan', action='store_true')
    mode.add_argument('--publish', type=Path)
    mode.add_argument('--verify', metavar='SEAL')
    args = cli.parse_args()
    if args.freeze:
        freeze(args.freeze)
    if args.freeze or args.plan:
        print('plan',digest(checked()))
    else:
        if args.publish:
            publish(args.publish)
        result = report(read(HERE/'transport.json.gz'))
        need(encode(result) == encode(read(HERE/'report.json')) and (not args.verify or result['seal'] == args.verify),
             'unbound or changed report')
        print(json.dumps(result,indent=2))
