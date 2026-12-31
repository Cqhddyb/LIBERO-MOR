"""Account for 0..3, the stopped 4..10 and the unissued 11..95 without reopening a task."""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import csv
import gzip
from hashlib import sha256
from io import StringIO
import multiprocessing as mp
import os
from pathlib import Path
import sys
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit367 as audit
import run367 as runner
from plan367 import (ARMS, HERE, VIEWS, encode, group, locked, need, pin, read, save, task)

PLAN = '862c58b1c0251abb4a28585b81af4d7616afd08d97f424ac15e3d470c54a0a46'
PILOT = '35c8180271d45566e6b00c639646f256efe444adadfb1da4e5bfc3a819a7061a'
STOP = 'e1f03a108d41d3c1db5e646e41ad276342def0203c9fea7b403bedb3a6dd598f'
TAIL = range(11, 96)
MISMATCH = 'role-dependent reset, history or image'


def permit():
    return dict(phase='tail', plan=PLAN, pilot=PILOT, stopped=STOP, indices=list(TAIL),
                source=sha256(Path(__file__).read_bytes().replace(b'\r\n', b'\n')).hexdigest())


def rejected(pair):
    """Only an initial two-shot RGB mismatch. No tolerance and no replacement capture."""
    try:
        audit.screen(pair)  # validates *both* records before checking equality
    except ValueError as err:
        if str(err) != MISMATCH:
            raise
    else:
        raise ValueError('not a mismatch')
    a, b = pair
    need(all(encode(a[f]) == encode(b[f]) for f in ('start', 'mask', 'pixels')), 'non-RGB drift')
    bad = ['unequal_'+v for v in VIEWS if a['rgb'][v] != b['rgb'][v]]
    need(bad, 'missing RGB difference')
    return bad


def recount(doc, i):
    try:
        return audit.recount_group(doc, i, PLAN)
    except ValueError as ex:
        if str(ex) != MISMATCH:
            raise
    need(i >= 10 and doc['arms'] == [], 'unregistered evidence or action on excluded start')
    return dict(index=i, graph=group(i)['graph'], status='rejected', exclusions=rejected(doc['screens']), scores=[])


def starts(folder, i):
    pair = []
    for r in (0, 1):
        unit = folder/f'role-{r}'
        job = task.generate(i, r)[0]
        need(read(unit/'screen.spent') == job['request'] and
             sha256((unit/'input.bddl').read_bytes()).hexdigest() == job['bddl'], 'wrong screen or BDDL')
        pair.append(read(unit/'screen.json'))
    return pair


def stated(folder, i):
    need({x.name for x in folder.iterdir()} == {'role-0', 'role-1'}, 'action or unknown evidence')
    doc = dict(index=i, plan=PLAN, screens=starts(folder, i), arms=[])
    rejected(doc['screens'])
    return doc


def originals(base=None):
    need(locked() == PLAN, 'changed experiment')
    pilot, summary = audit.verify('pilot', PLAN)
    prefix = read(HERE/'stopped-04-10.json.gz')
    need(pin(summary) == PILOT and pin(prefix) == STOP and len(prefix) == 7, 'changed archive')
    for i,d in enumerate(prefix, 4):
        recount(d, i)
    need(rejected(prefix[-1]['screens']) == ['unequal_robot0_eye_in_hand'], 'wrong stop reason')
    if base is not None:
        import numpy as np
        for phase, docs in [('pilot', pilot), ('rest', prefix)]:
            root = base/f'MOR-367-{phase}-{PLAN[:12]}'
            old = dict(plan=PLAN, phase=phase, pilot=PILOT if phase == 'rest' else None)
            need(read(root/'reserved.json') == old and
                 {x.name for x in root.iterdir() if x.name.isdigit()} == {str(d['index']) for d in docs},
                 'wrong dispatch set')
            for d in docs:
                i = d['index']
                unit = root/str(i)
                if i == 10:
                    need(encode(stated(unit, i)) == encode(d), 'changed stopped pair')
                    continue
                need(encode(read(unit/'verified.json')) == encode(d) and
                     encode(starts(unit, i)) == encode(d['screens']) and
                     {f.name for f in unit.iterdir()} == {'role-0', 'role-1', 'verified.json', *group(i)['keys']},
                     'changed or extra dispatch')
                for arm in d['arms']:
                    path = unit/arm['key']
                    tape = np.load(path/'actions.npy', allow_pickle=False)
                    need(all(read(path/(k+'.spent')) == arm['key'] for k in ('control', 'replay')) and
                         encode(read(path/'verified.json')) == encode(arm) and
                         encode(read(path/'measured.json')) == encode({k:arm[k] for k in ('motion','key','wall_ns')})
                         and tape.shape == (280,7) and tape.dtype == np.float32 and
                         sha256(tape.tobytes()).hexdigest() == arm['motion']['commands'], 'changed old command')
    return pilot+prefix


def panel(docs):
    need(type(docs) is list and len(docs) == 96, 'missing design')
    rows = [recount(d,i) for i,d in enumerate(docs)]
    accepted = [r['index'] for r in rows if r['status'] == 'paired']
    roster = [task.generate(i, j)[0] for i in accepted for j in (0, 1)]
    by_surface = {room:audit.counts([r for r in rows if r['graph'].startswith(room+'--')])
                  for room in task.atlas.ARENAS}
    summary = dict(plan=PLAN, supplement=pin(permit()), ledger=pin(docs), scores=pin(rows), totals=audit.counts(rows),
                   surfaces=by_surface, paired_ids=accepted, qualified_graphs=len({j['graph'] for j in roster}),
                   ordered_meanings=len({tuple(j['semantic']) for j in roster}), qualified_requests=len(roster),
                   requests=pin([j['request'] for j in roster]), policy_runs=0)
    out = StringIO()
    writer = csv.writer(out, lineterminator='\n')
    writer.writerow(['index', 'surface', 'seed', 'target', 'reference', 'role', 'request', 'eligible', 'status',
                     'initial_exclusions', 'initial_target_to_ref_um', 'relation20', 'own_strict', 'swapped_strict',
                     'first_contact_tick', 'first_strict20', 'last_gap_um', 'bilateral_ticks', 'peak_height_um',
                     'peak_tilt_mdeg', 'protected_displacement_um2', 'other_contact_ticks'])
    for row, doc in zip(rows, docs, strict=True):
        i = row['index']
        for j in (0, 1):
            job = task.generate(i,j)[0]
            gap = doc['screens'][0]['start']['gap_um']
            fields = [None]*11
            if row['scores']:
                own = row['scores'][j][j]
                fields = [int(own['relation20']), int(own['strict']), int(row['scores'][j][1-j]['strict']),
                          own['first_touch'], own['first_strict20'], own['final_gap_um'], own['bilateral_ticks'],
                          own['max_height_um'], own['max_tilt_mdeg'], own['protected_um2'], own['other_ticks']]
            writer.writerow([i, job['room'], job['seed'], *job['semantic'], j, job['request'], int(i in accepted),
                             row['status'], ';'.join(row['exclusions']), gap if not j else -gap, *fields])
    return summary, out.getvalue().encode('ascii')


def collect(root, i, primary, verifier, stopped):
    need(i in TAIL, 'never reopen a spent group')
    try:
        return runner.collect(root, i, primary, verifier, PLAN, stopped)
    except ValueError as ex:
        if str(ex) != MISMATCH:
            raise
    folder = root/str(i)
    doc = stated(folder, i)
    print('initial rejection', i, rejected(doc['screens']), flush=True)
    save(folder/'verified.json', doc)
    return doc


def lane(root, ids, stopped):
    cfg = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=runner.initialize, initargs=(root, PLAN))
    with ProcessPoolExecutor(**cfg) as primary, ProcessPoolExecutor(**cfg) as verifier:
        try:
            return {i:collect(root, i, primary, verifier, stopped) for i in ids}
        except BaseException:
            stopped.set()
            raise


def dispatch(base):
    need(base.is_dir() and not base.is_relative_to(runner.ROOT), 'external directory required')
    order = permit()
    need(encode(order) == encode(read(HERE/'release.json')), 'phase closed')
    root = base/('MOR-367-tail-'+PLAN[:12])
    os.environ.update(runner.platform.environment(root))
    for k in ('MUJOCO_EGL_DEVICE_ID', 'PYOPENGL_PLATFORM', 'ATLAS_POLICY_DEVICE'):
        os.environ.pop(k, None)
    runner.profile()
    prior = originals(base)
    root.mkdir(exist_ok=False)
    save(root/'reserved.json', order)
    stopped = Event()
    with ThreadPoolExecutor(max_workers=3) as pool:
        lanes = [pool.submit(lane, root, TAIL[k::3], stopped) for k in range(3)]
        docs = {i:d for future in lanes for i,d in future.result().items()}
    need(permit() == order and locked() == PLAN, 'source drift')
    result, _ = panel(prior+[docs[i] for i in TAIL])
    save(root/'complete.json', result)
    print('sealed', pin(result), result['totals'], flush=True)


def publish(root):
    need(read(root/'reserved.json') == permit(), 'wrong reservation')
    docs = [read(root/str(i)/'verified.json') for i in TAIL]
    result, csv_bytes = panel(originals()+docs)
    need(encode(result) == encode(read(root/'complete.json')), 'unsealed tail')
    with (HERE/'tail-11-95.json.gz').open('xb') as f:
        f.write(gzip.compress(encode(docs)+b'\n', mtime=0))
    with (HERE/'requests.csv').open('xb') as f:
        f.write(csv_bytes)
    save(HERE/'complete.json', result)


def verify():
    result, csv_bytes = panel(originals()+read(HERE/'tail-11-95.json.gz'))
    need(encode(result) == encode(read(HERE/'complete.json')) and
         (HERE/'requests.csv').read_bytes().replace(b'\r\n', b'\n') == csv_bytes, 'changed report or roster')
    return result


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument('--preflight', type=Path)
    mode.add_argument('--dispatch', type=Path)
    mode.add_argument('--publish', type=Path)
    args = cli.parse_args()
    if args.preflight:
        print(len(originals(args.preflight.resolve())), 'old designs; supplemental plan:', pin(permit()))
    elif args.dispatch:
        dispatch(args.dispatch.resolve())
    else:
        if args.publish:
            publish(args.publish.resolve())
        result = verify()
        print('complete', pin(result), result['totals'])
