"""Admission queue only for the previously unissued part of the original rest ticket.

There is no retry loop around execution or replay. Wait only *before* reservation.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import sys
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parent))
import suffix438 as first
from suffix438 import HERE, ROOT, REST, plan, physical, ref, read, save, need, digest, source, original, token

PREVIOUS = '35ee098fda4a2be1ead2b0968e0634de3bb6f4194faae0adb6fe74a730ddb872'
SECOND = HERE/'capacity.json'


def expected(i, field, j):
    if i in (1, 2, 3, 4, 5, 6) or i == 8 and (field == 'requests' or j < 2):
        return 'screen' if field == 'requests' else 'verified'
    if (i, field, j) == (8, 'keys', 2):
        return 'measured'
    return 'unissued'


def origin(store, root, ticket):
    prior = read(first.BREAK)
    need(not store.is_relative_to(ROOT) and not root.is_symlink() and
         read(root/'issued.spent') == ticket and digest(prior) == PREVIOUS == read(root/'takeover.spent') and
         prior['suffix_source'] == source(Path(first.__file__)), 'wrong store, prior or source')
    return prior


def snapshot(store, root, p, ticket):
    prior = origin(store, root, ticket)
    need(not any((root/f).exists() for f in ('queue.spent', 'evidence.json', 'result.json')) and
         not any((HERE/f).exists() for f in ('rest.seal.json', 'rest.json.gz')), 'closed or unknown')
    doc = dict(release=REST, groups=[])
    slots = []
    for i in ticket['groups']:
        g = p['groups'][i]
        screens, units = [], []
        for field, out in [('requests', screens), ('keys', units)]:
            for j, key in enumerate(g[field]):
                state = expected(i, field, j)
                obj = original(store/key, g, field, j, state, screens)
                slots.append([key, state, digest(obj) if obj is not None else None])
                if obj is not None:
                    out.append(obj)
        if screens:
            need(not ref.screen(screens), 'inconsistent screen')
        doc['groups'].append(dict(index=i, screens=screens, units=units))
    first.verify_prefix(doc, prior)
    counts = {k:sum(st == k for _, st, _ in slots) for k in ('verified','measured','screen','unissued')}
    need(counts == dict(verified=32, measured=1, screen=28, unissued=47) and
         [x[0] for x in slots] == [x[0] for x in prior['slots']], 'not the exact frontier')
    return dict(previous=PREVIOUS, release=REST, counts=counts, slots=slots, queue=source(Path(__file__))), doc


def verify_both(doc, checkpoint):
    first.verify_prefix(doc, read(first.BREAK))
    for n, g in enumerate(doc['groups'][:7]):
        section = checkpoint['slots'][9*n:9*n+9]
        for (_, state, stamp), obj in zip(section, g['screens']+g['units'], strict=True):
            if state == 'measured':
                obj = {k:obj[k] for k in ('motion', 'wall_ns')}
            if state != 'unissued':
                need(digest(obj) == stamp, 'changed prefix')


def memory():
    mem = (ctypes.c_uint64*8)()
    mem[0] = ctypes.sizeof(mem)
    need(sys.platform == 'win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)), 'unknown memory')
    return mem[2]/2**30


class Lane:
    """The parent has no in-flight request between calls. Retire cached workers before waiting."""
    def __init__(self, store, root, p, checkpoint):
        self.store, self.root, self.p, self.checkpoint = store, root, p, checkpoint
        self.pools = {}
        self.starting = True

    def close(self):
        for pool in self.pools.values():
            pool.shutdown(wait=True)
        self.pools.clear()

    def admit(self, kind):
        import vla_diag_pair_runtime as rt
        deadline = monotonic()+600
        passes = 0
        while True:
            need(not (self.store/'STOP').exists() and not (self.root/'STOP').exists() and
                 shutil.disk_usage(self.store).free > 20*2**30 and monotonic() < deadline, 'no admission')
            m = memory()
            if m < 8.8 and self.pools:
                self.close()
                continue
            if m > (11 if self.starting else 8.8):
                passes += 1
                if passes >= (3 if self.starting else 1):
                    break
            else:
                passes = 0
            sleep(3)
        self.starting = False
        need(source(Path(__file__)) == self.checkpoint['queue'] and
             all(source(ROOT/k) == value for k, value in self.p['sources'].items()), 'source drift')
        if kind not in self.pools:
            self.pools[kind] = ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context('spawn'),
                initializer=rt.sim.initialize, initargs=(self.root, rt.sim.locked()))
        physical.resources(self.store)
        return self.pools[kind]


def dispatch(store, root, p, ticket, checkpoint, doc):
    import vla_diag_pair_runtime as rt
    os.environ.update(rt.sim.platform.environment(store))
    for name in ('MUJOCO_EGL_DEVICE_ID', 'PYOPENGL_PLATFORM', 'ATLAS_POLICY_DEVICE'):
        os.environ.pop(name, None)
    rt.sim.profile()
    lane = Lane(store, root, p, checkpoint)
    remaining = doc['groups'][6:]
    need([r['index'] for r in remaining] == [8, 10, 11, 12, 13, 15], 'wrong queue')
    try:
        lane.admit('replay')
        need(snapshot(store, root, p, ticket)[0] == checkpoint, 'changed during admission')
        save(root/'queue.spent', digest(checkpoint))
        for r in remaining:
            i = r['index']
            screens, units = r['screens'], r['units']
            for field, out in [('requests', screens), ('keys', units)]:
                if field == 'keys' and ref.screen(screens):
                    break
                for j, key in enumerate(p['groups'][i][field]):
                    state = expected(i, field, j)
                    if state in ('screen', 'verified'):
                        continue
                    args = store/key, i, j, None if field == 'requests' else screens[0]['start']
                    if state == 'measured':
                        need((i, field, j) == (8, 'keys', 2), 'only one pending replay')
                        folder = store/key
                        one, m = None, units.pop()
                        need(m == original(folder, p['groups'][i], field, j, state, screens), 'changed pending')
                    else:
                        need(state == 'unissued' and len(out) == j, 'wrong frontier')
                        primary = lane.admit('measure')
                        folder = rt.reserve(store, key)
                        save(folder/'issued.spent', key)
                        print('issued', i, field, j, flush=True)
                        one, m = primary.submit(rt.once, p['host'], physical.execute, *args, None).result(timeout=240)
                        save(folder/'measured.json', m)
                    if field == 'requests':
                        screens.append(m)
                        continue
                    permit = token(m)
                    secondary = lane.admit('replay')
                    save(folder/'replay.spent', permit)
                    print('first replay', i, j, flush=True)
                    two, v = secondary.submit(rt.once, p['host'], physical.execute, *args, permit).result(timeout=240)
                    need(two != one and len(units) == j, 'unmatched replay')
                    u = dict(m, **v)
                    save(folder/'verified.json', u)
                    units.append(u)
                    print('verified', i, j, flush=True)
            lane.close()
    finally:
        lane.close()
    verify_both(doc, checkpoint)
    result = plan.assess(p, 'rest', doc)
    save(root/'evidence.json', doc)
    save(root/'result.json', result)
    print('complete', digest(doc))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('store', type=Path)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--checkpoint', action='store_true')
    for name in ('preflight', 'first-issue', 'publish'):
        how.add_argument('--'+name, metavar='PIN')
    a = cli.parse_args()
    store = a.store.resolve(strict=True)
    root = store/('lift-'+REST)
    p = plan.locked()
    ticket = plan.release(p, 'rest')
    need(ticket == read(HERE/'rest.release.json') and digest(ticket) == REST, 'wrong original permit')
    if a.publish:
        origin(store, root, ticket)
        checkpoint = read(SECOND)
        need(a.publish == digest(checkpoint) == read(root/'queue.spent') and
             checkpoint['queue'] == source(Path(__file__)), 'bad queue')
        verify_both(read(root/'evidence.json'), checkpoint)
        physical.publish(p, ticket, store)
    else:
        checkpoint, doc = snapshot(store, root, p, ticket)
        if a.checkpoint:
            save(SECOND, checkpoint)
        need(checkpoint == read(SECOND) and (a.checkpoint or (a.preflight or a.first_issue) == digest(checkpoint)),
             'changed custody')
        print('checkpoint', digest(checkpoint), checkpoint['counts'], flush=True)
        if a.first_issue:
            dispatch(store, root, p, ticket, checkpoint, doc)
