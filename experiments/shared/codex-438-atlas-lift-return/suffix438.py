"""One exact custody boundary. Never resumable by changing a counter or selecting another directory."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import control438 as physical
from control438 import plan, HERE, ROOT, task, ref, canonical, digest, need, save, read, sha, source

REST = '64c96b14b0da75e9ffcbf852508093cafb8072df0b29101742005924fbaca151'
BREAK = HERE/'interruption.json'


def status(i, field, j):
    if i in (1, 2, 3) or i == 4 and (field == 'requests' or j == 0):
        return 'screen' if field == 'requests' else 'verified'
    if (i, field, j) == (4, 'keys', 1):
        return 'measured'
    return 'unissued'


def token(m):
    return dict(motion=digest(m['motion']), commands=m['motion']['commands'])


def original(folder, g, field, j, mode, screens):
    key = g[field][j]
    need(folder.name == key and not folder.is_symlink(), 'wrong custody')
    if mode == 'unissued':
        need(not folder.exists(), 'not an unissued key')
        return None
    wanted = {'input.bddl', 'measured.json', 'issued.spent'}
    if field == 'keys':
        wanted.add('applied.bin')
        if mode == 'verified':
            wanted.update(('replay.spent', 'verified.json'))
    need({f.name for f in folder.iterdir()} == wanted and
         all(f.is_file() and not f.is_symlink() for f in folder.iterdir()), 'missing or extra original')
    need(read(folder/'issued.spent') == key and sha((folder/'input.bddl').read_bytes()) == g['bddl'][j%4],
         'unbound original')
    m = read(folder/'measured.json')
    if field == 'requests':
        return m
    motion = m['motion']
    tape = (folder/'applied.bin').read_bytes()
    need(len(tape) == 280*28 and sha(tape) == motion['commands'] and motion['start'] == digest(screens[0]['start'])
         and motion['key'] == key and motion['sim_us'] == 14000000 and 0 < m['wall_ns'] < task.WALL_NS and
         len(motion['signals']) == task.TICKS and all(plan.valid(motion[k]) for k in ('states','raw')) and
         (motion['commands'] == ref.IDLE) == (j == 4), 'unmatched execution')
    if mode == 'measured':
        return m
    u = read(folder/'verified.json')
    need(read(folder/'replay.spent') == token(m) and u['replayed'] == digest(motion) and
         {k:u[k] for k in ('motion','wall_ns')} == m and 0 < u['replay_ns'] < task.WALL_NS, 'bad original replay')
    return u


def custody(store, root, p, ticket):
    need(not store.is_relative_to(ROOT) and not root.is_symlink() and
         read(root/'issued.spent') == ticket and not (root/'takeover.spent').exists() and
         not (root/'evidence.json').exists() and not (root/'result.json').exists() and
         not (HERE/'rest.seal.json').exists() and not (HERE/'rest.json.gz').exists(), 'closed')
    doc = dict(release=REST, groups=[])
    stamps = []
    for i in ticket['groups']:
        g = p['groups'][i]
        screens, units = [], []
        for field, out in [('requests', screens), ('keys', units)]:
            for j, key in enumerate(g[field]):
                st = status(i, field, j)
                value = original(store/key, g, field, j, st, screens)
                stamps.append([key, st, digest(value) if value is not None else None])
                if value is not None:
                    out.append(value)
        if screens:
            need(not ref.screen(screens), 'previous screen incomplete or excluded')
        doc['groups'].append(dict(index=i, screens=screens, units=units))
    counts = {kind:sum(s == kind for _, s, _ in stamps) for kind in ('verified','measured','screen','unissued')}
    need(counts == dict(verified=16, measured=1, screen=16, unissued=75), 'unknown break')
    return dict(plan=digest(p), release=REST, counts=counts, slots=stamps, suffix_source=source(Path(__file__))), doc


def run(store, root, p, ticket, checkpoint, doc):
    import vla_diag_pair_runtime as rt
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k, None)
    rt.sim.profile()

    def guard():
        physical.resources(store)
        need(not (root/'STOP').exists() and all(source(ROOT/k) == v for k, v in p['sources'].items()) and
             source(Path(__file__)) == checkpoint['suffix_source'], 'stopped or drift')

    guard()
    save(root/'takeover.spent', digest(checkpoint))
    remaining = doc['groups'][3:]
    need([g['index'] for g in remaining] == [4, 5, 6, 8, 10, 11, 12, 13, 15], 'wrong suffix')
    for offset in range(0, len(remaining), 2):
        guard()
        opts = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=rt.sim.initialize,
                    initargs=(root, rt.sim.locked()))
        with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as verifier:
            for record in remaining[offset:offset+2]:
                i = record['index']
                screens, units = record['screens'], record['units']
                for field, out in [('requests', screens), ('keys', units)]:
                    if field == 'keys' and ref.screen(screens):
                        break
                    for j, key in enumerate(p['groups'][i][field]):
                        st = status(i, field, j)
                        if st in ('screen','verified'):
                            continue
                        guard()
                        args = store/key, i, j, None if field == 'requests' else screens[0]['start']
                        if st == 'measured':
                            need((i, field, j) == (4, 'keys', 1), 'only the pending replay')
                            folder = store/key
                            one, m = None, units.pop()
                            need(m == original(folder, p['groups'][i], field, j, st, screens), 'changed pending tape')
                        else:
                            need(st == 'unissued' and len(out) == j, 'not at original frontier')
                            folder = rt.reserve(store, key)
                            save(folder/'issued.spent', key)
                            print('issued', i, field, j, flush=True)
                            one, m = primary.submit(rt.once, p['host'], physical.execute, *args, None).result(timeout=240)
                            save(folder/'measured.json', m)
                        if field == 'requests':
                            screens.append(m)
                            continue
                        guard()
                        permit = token(m)
                        save(folder/'replay.spent', permit)
                        print('first replay', i, j, flush=True)
                        two, v = verifier.submit(rt.once, p['host'], physical.execute, *args, permit).result(timeout=240)
                        need(one != two and len(units) == j, 'wrong replay')
                        u = dict(m, **v)
                        save(folder/'verified.json', u)
                        units.append(u)
                        print('verified', i, j, flush=True)
    verify_prefix(doc, checkpoint)
    result = plan.assess(p, 'rest', doc)
    save(root/'evidence.json', doc)
    save(root/'result.json', result)
    print('complete', digest(doc))


def verify_prefix(doc, checkpoint):
    for offset, r in enumerate(doc['groups'][:4]):
        prefix = checkpoint['slots'][offset*9:offset*9+9]
        for (_, mode, stamp), obj in zip(prefix, r['screens']+r['units'], strict=True):
            if mode == 'measured':
                obj = {k:obj[k] for k in ('motion', 'wall_ns')}
            if mode != 'unissued':
                need(digest(obj) == stamp, 'altered original')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('store', type=Path)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--checkpoint', action='store_true')
    for opt in ('preflight', 'first-suffix', 'publish'):
        how.add_argument('--'+opt, metavar='PIN')
    a = cli.parse_args()
    store = a.store.resolve(strict=True)
    p = plan.locked()
    ticket = plan.release(p, 'rest')
    root = store/('lift-'+REST)
    need(ticket == read(HERE/'rest.release.json') and digest(ticket) == REST, 'wrong original permit')
    if a.publish:
        checkpoint = read(BREAK)
        need(a.publish == digest(checkpoint) == read(root/'takeover.spent') and
             checkpoint['suffix_source'] == source(Path(__file__)), 'wrong takeover')
        verify_prefix(read(root/'evidence.json'), checkpoint)
        physical.publish(p, ticket, store)
    else:
        checkpoint, doc = custody(store, root, p, ticket)
        if a.checkpoint:
            save(BREAK, checkpoint)
        need(checkpoint == read(BREAK) and (a.checkpoint or (a.preflight or a.first_suffix) == digest(checkpoint)),
             'custody change')
        print('checkpoint', digest(checkpoint), checkpoint['counts'], flush=True)
        if a.first_suffix:
            run(store, root, p, ticket, checkpoint, doc)
