"""One exclusive sidecar for the five untouched original starts. No retries or new motion keys."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic, sleep
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))
import isolated498 as book
import robot498 as robot
from panel498 import ARMS, HERE, ROOT, OLD, canonical, digest, locked, need, read, save
from robot498 import guard, capacity, put, sha

TRACE = 'da9fa33d41ddf1a8714dbc439d93d36b148d4591b7193a74ab2665a4dfa3a453'
REASON = 'unstable or invalid handover'
exists = os.path.lexists


def initial_error(index, arm, token, exc, frames):
    return (index in book.REMAINING and arm == 'four' and token is None and
            type(exc) is ValueError and exc.args == (REASON,) and frames == [
                (HERE/'robot498.py', 74, 'execute'), (OLD/'control434.py', 80, '__init__'),
                (ROOT/'scripts/vla_diag_atlas_slide.py', 25, 'need')])


def call(root, index, arm, key, token):
    try:
        return robot.execute(root, index, arm, key, token)
    except ValueError as exc:
        frames = [(Path(f.filename).resolve(), f.lineno, f.name) for f in traceback.extract_tb(exc.__traceback__)[1:]]
        if not initial_error(index, arm, token, exc, frames):
            raise
        return dict(refused=REASON)


def census(roots, name, issued):
    need([r for r in roots if exists(r/name)] == (roots[:1] if issued else []), 'missing or occupied identity')
    if issued:
        need((roots[0]/name).resolve(strict=True) == roots[0]/name, 'redirected path')


def refusal(spec, roots):
    for j, k in enumerate(spec['keys']):
        census(roots, k, j == 0)
    key = spec['keys'][0]
    folder = roots[0]/key
    need({x.name for x in folder.iterdir()} == {'issued.spent','input.bddl'} and
         read(folder/'issued.spent') == key and sha((folder/'input.bddl').read_bytes()) == spec['bddl'][0],
         'cannot classify the uncompleted start')
    return book.rejected(spec)


def original(p, roots, trace):
    store = roots[0]
    name = 'excursion-'+book.ORIGINAL
    census(roots, name, True)
    root = store/name
    raw = trace.read_bytes()
    lines = raw.decode().splitlines()
    need(sha(raw) == TRACE and [v for v in lines if v.startswith(('issued','returned','closed'))] ==
         ['issued primary 2 four'] and lines[-1] == 'ValueError: '+REASON and
         any('control434.py", line 80, in __init__' in line for line in lines), 'not the initial refusal')
    need(digest(read(root/'issued.spent')) == book.ORIGINAL and not any(exists(root/x) for x in
         ('closed','evidence.json')) and not any(exists(HERE/name) for name in ('transfer.json.gz','transfer.seal.json')),
         'unexpected original batch state')
    refusal(p['groups'][2], roots)
    return root


def fresh(p, roots, trace):
    root = original(p, roots, trace)
    guard(roots[0], root)
    need(not exists(root/'isolation') and not any(exists(HERE/f) for f in
         ('isolated.json.gz','isolated.seal.json')), 'isolation already taken')
    for i in book.REMAINING:
        for k in p['groups'][i]['keys']:
            census(roots, k, False)
    return root


def raw_group(spec, roots, item):
    if 'rejected' in item:
        need(refusal(spec, roots) == item, 'bad refusal')
        return
    book.completed(spec, item['units'])
    owners = []
    for j, (k, u) in enumerate(zip(spec['keys'], item['units'], strict=True)):
        census(roots, k, True)
        folder = roots[0]/k
        raw = (folder/'applied.bin').read_bytes()
        pids = read(folder/'pids.json')
        m = u['motion']
        need(read(folder/'issued.spent') == k and read(folder/'verified.json') == u and
             len(pids) == len(set(pids)) == 2 and all(type(pid) is int and pid > 0 for pid in pids) and
             read(folder/'measured.json') == {x:u[x] for x in ('motion','screen','wall_ns')} and
             read(folder/'replay.spent') == dict(motion=digest(m), commands=m['commands']) and
             sha((folder/'input.bddl').read_bytes()) == spec['bddl'][int(j==1)] and
             len(raw) == 280*28 and sha(raw) == m['commands'], 'wrong original')
        owners.append(pids)
    need(owners[0] == owners[1] == owners[2], 'unexpected worker change')


def group(p, roots, root, side, ticket, i, rt):
    store = roots[0]
    spec = p['groups'][i]
    guard(store, root)
    for k in spec['keys']:
        census(roots, k, False)
    folder = rt.reserve(side, str(i))
    save(folder/'issued.spent', dict(release=digest(ticket), index=i, keys=spec['keys']))
    owners = {}
    for replay in (False, True):
        guard(store, root)
        need(capacity() > 9, 'worker capacity')
        with ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context('spawn'), initializer=rt.sim.initialize,
                                 initargs=(folder, rt.sim.locked())) as worker:
            for arm, key in zip(ARMS, spec['keys'], strict=True):
                guard(store, root)
                need(not any(exists(x/'STOP') for x in [*roots,side,folder]) and
                     locked() == p and book.release(p) == ticket, 'stop or source drift')
                census(roots, key, replay)
                if not replay:
                    dest = rt.reserve(store, key)
                    save(dest/'issued.spent', key)
                    token = None
                else:
                    dest = store/key
                    primary = read(dest/'measured.json')
                    m = primary['motion']
                    token = dict(motion=digest(m), commands=m['commands'])
                    save(dest/'replay.spent', token)
                print('issued', 'replay' if replay else 'primary', i, arm, flush=True)
                pid, unit = worker.submit(rt.once, p['host'], call, root, i, arm, key, token).result(timeout=210)
                guard(store, root)
                if unit == dict(refused=REASON):
                    need(not replay and not owners and arm == 'four', 'not a first-arm refusal')
                    return refusal(spec, roots)
                if replay:
                    need(pid != owners[key], 'same process')
                    save(dest/'pids.json', [owners[key],pid])
                    save(dest/'verified.json', dict(primary, **unit))
                else:
                    owners[key] = pid
                    save(dest/'measured.json', unit)
                print('returned', i, arm, flush=True)
    return dict(index=i, units=[read(store/k/'verified.json') for k in spec['keys']])


def run(p, roots, trace, ticket):
    import vla_diag_pair_runtime as rt
    store = roots[0]
    root = fresh(p, roots, trace)
    os.environ.update(rt.sim.platform.environment(store))
    for name in ('ATLAS_POLICY_DEVICE','MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM'):
        os.environ.pop(name, None)
    rt.sim.profile()
    samples = []
    until = monotonic()+420
    while monotonic() < until:
        guard(store, root)
        samples = (samples+[capacity()])[-3:]
        if len(samples) == 3 and min(samples) > 10:
            break
        sleep(3)
    else:
        raise ValueError('not admitted')
    need(locked() == p and book.release(p) == ticket and fresh(p, roots, trace) == root and
         not any(exists(x/'STOP') for x in roots), 'preflight changed')
    print('headroom', samples, flush=True)
    side = rt.reserve(root, 'isolation')
    save(side/'issued.spent', ticket)
    items = [refusal(p['groups'][2], roots)]
    for i in book.REMAINING:
        item = group(p, roots, root, side, ticket, i, rt)
        guard(store, root)
        raw_group(p['groups'][i], roots, item)
        save(side/str(i)/'receipt', item)
        items.append(item)
        print('group closed', i, 'refusal' if 'rejected' in item else 'replayed', flush=True)
    doc = dict(release=digest(ticket), groups=items)
    report = book.assess(p, ticket, doc)
    save(side/'evidence.json', doc)
    save(side/'closed', dict(evidence=digest(doc), report=digest(report)))
    print('isolation closed', digest(doc))


def publish(p, roots, trace, ticket):
    side = original(p, roots, trace)/'isolation'
    doc = read(side/'evidence.json')
    report = book.assess(p, ticket, doc)
    seal = dict(evidence=digest(doc), report=digest(report))
    need(read(side/'issued.spent') == ticket and read(side/'closed') == seal, 'missing closure')
    for i, item in zip(book.REMAINING, doc['groups'][1:], strict=True):
        spec = p['groups'][i]
        need(read(side/str(i)/'issued.spent') == dict(release=digest(ticket),index=i,keys=spec['keys']) and
             read(side/str(i)/'receipt') == item, 'bad receipt')
        raw_group(spec, roots, item)
    buf = (canonical(doc)+'\n').encode('ascii')
    need(not any(x in buf for x in (b'\\',b'@',b'/data/',b'D:/',b'GPU-')), 'unexpected private data')
    put(HERE/'isolated.json.gz', gzip.compress(buf,mtime=0))
    save(HERE/'isolated.seal.json', seal)
    print('published', seal, 'eligible', book.check()['eligible'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('preflight','release','issue','publish'))
    parser.add_argument('--roots', type=Path, required=True)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--pin')
    args = parser.parse_args()
    roots = [Path(x).resolve(strict=True) for x in read(args.roots)]
    need(len(roots) == len(set(roots)) == 33 and all(x.is_dir() and not x.is_relative_to(ROOT) and
         x.parent == roots[0].parent for x in roots) and roots[0].name == 'MOR-403-pair-host', 'private census')
    p = locked()
    ticket = book.release(p)
    if args.mode == 'release':
        fresh(p, roots, args.trace)
        save(HERE/'isolated.release.json', ticket)
    else:
        need(args.pin == digest(ticket) and ticket == read(HERE/'isolated.release.json'), 'wrong release pin')
        if args.mode == 'preflight':
            fresh(p, roots, args.trace)
        elif args.mode == 'issue':
            run(p, roots, args.trace, ticket)
        else:
            publish(p, roots, args.trace, ticket)
    print(args.mode, digest(ticket))
