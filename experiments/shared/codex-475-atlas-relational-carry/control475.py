"""Organizer-only, CPU-only one-shot controls. Privileged poses are never policy inputs."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes
import gzip
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import sys
from time import monotonic, sleep

sys.path.insert(0, str(Path(__file__).resolve().parent))
import carry475 as plan
import control438 as lift
from carry475 import HERE, ROOT, task, need, canonical, digest, read, save, source, ref
from vla_diag_pair_host import sha



class Lane:
    """Only wait at a quiescent frontier. Never retry work, even after retirement."""
    def __init__(self, store, root, p):
        self.store, self.root, self.plan = store, root, p
        self.pools = {}

    def close(self):
        for pool in self.pools.values():
            pool.shutdown(wait=True)
        self.pools.clear()

    def admit(self, kind):
        import vla_diag_pair_runtime as rt
        deadline = monotonic()+600
        while True:
            need(not (self.store/'STOP').exists() and not (self.root/'STOP').exists() and
                 shutil.disk_usage(self.store).free > 20*2**30 and monotonic() < deadline, 'stop or no capacity')
            mem = (ctypes.c_uint64*8)()
            mem[0] = ctypes.sizeof(mem)
            need(sys.platform == 'win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)),
                 'unknown memory')
            if mem[2] > 8.8*2**30:
                break
            self.close()
            sleep(3)
        need(all(source(ROOT/name) == pin for name, pin in self.plan['sources'].items()), 'source drift')
        if kind not in self.pools:
            self.pools[kind] = ProcessPoolExecutor(max_workers=1, mp_context=mp.get_context('spawn'),
                initializer=rt.sim.initialize, initargs=(self.root, rt.sim.locked()))
        lift.resources(self.store)
        return self.pools[kind]


def monitor(env, job):
    m, start, raw = lift.monitor(env, job)
    start['line_um'] = [round(float(x)*1e6) for x in m.origin[1, :2]-m.origin[0, :2]]
    task.axis(start['line_um'], 0)
    return m, start, raw


def commands(m, arm, line):
    import numpy as np
    role = arm%4
    from run213 import base, osc
    centre, half = m.box(role//2)
    h = 2*half[2]
    need(.01 < h < .16 and .01 < 2*min(half[:2]) < .13, 'unsupported box')
    grasp = centre.copy()
    grasp[2] += (.0125 if h < .04 else h-.027)-half[2]
    start, current = base.tcp(m.env)
    rot = lift.orientation(m, current, 2*half[0]+.005 < 2*half[1])
    top = m.top+.13-grasp[2]
    ax, ay, length2 = task.axis(line, role)
    travel = np.array([ax, ay, 0.])*(0. if arm == 4 else .08/np.sqrt(length2))
    # Tick, vertical offset, horizontal fraction, gripper. Vertical control has the same timing.
    knots = ((42, top, 0, -1), (75, 0., 0, -1), (82, 0., 0, -1), (103, 0., 0, 1),
             (125, .070, 0, 1), (146, .070, 1, 1), (171, .070, 1, 1), (192, .070, 0, 1),
             (211, .003, 0, 1), (216, .003, 0, 1), (230, .003, 0, -1), (258, top, 0, -1), (280, top, 0, -1))
    before = 0
    for end, dz, frac, grip in knots:
        target = grasp+osc.Z*dz+travel*frac
        for tick in range(before+1, end+1):
            xyz = start+(target-start)*((tick-before)/(end-before))
            yield osc.command((xyz, rot, grip), base.tcp(m.env))
        before, start = end, target


def execute(folder, i, arm, initial, token):
    import numpy as np
    import vla_diag_pair_runtime as rt
    from run213 import engine
    g = plan.group(i)
    screen = initial is None
    key = g['requests' if screen else 'keys'][arm]
    need(folder.name == key == read(folder/'issued.spent') and not (screen and token), 'wrong issue')
    job, text = task.generate(i, arm%4)
    path = folder/'input.bddl'
    if token is None:
        lift.put(path, text.encode())
    else:
        need(read(folder/'replay.spent') == token, 'unauthorized replay')
        raw = (folder/'applied.bin').read_bytes()
        need(sha(raw) == token['commands'], 'private tape mismatch')
        tape = np.frombuffer(raw, dtype='<f4').reshape(280, 7)
    need(sha(path.read_bytes()) == job['bddl'], 'bad BDDL')
    env = engine(path, job['seed'])
    try:
        ref.check_spec(job, env.env.parsed_problem)
        need(not env.env.use_camera_obs and env.env.action_dim == 7, 'unexpected I/O')
        m, start, _ = monitor(env, job)
        if screen:
            return rt.sim.pictures(m, start)
        need(canonical(start) == canonical(initial), 'unmatched initial pose')
        if token is None:
            tape = rt.sim.commands(m, 'idle') if arm == 5 else commands(m, arm, start['line_um'])
        motion, applied, elapsed = rt.sim.execute(m, start, key, plan.ARMS[arm], tape)
        if token is None:
            lift.put(folder/'applied.bin', applied.tobytes())
            return dict(motion=motion, wall_ns=elapsed)
        need(digest(motion) == token['motion'] and applied.tobytes() == raw, 'independent replay mismatch')
        return dict(replayed=digest(motion), replay_ns=elapsed)
    finally:
        env.close()


def fresh(p, ticket, store):
    lift.resources(store)
    root = store/('carry-'+digest(ticket))
    keys = [k for i in ticket['groups'] for a in ('requests', 'keys') for k in p['groups'][i][a]]
    need(not store.is_relative_to(ROOT) and store.is_dir() and not root.exists() and not root.is_symlink() and
         all(not (store/k).exists() and not (store/k).is_symlink() for k in keys) and
         all(not (HERE/(ticket['phase']+f)).exists() for f in ('.json.gz', '.seal.json')), 'spent or invalid root')
    return root


def run(p, ticket, store):
    import vla_diag_pair_runtime as rt
    root = fresh(p, ticket, store)
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID', 'PYOPENGL_PLATFORM', 'ATLAS_POLICY_DEVICE'):
        os.environ.pop(k, None)
    rt.sim.profile()
    need(rt.sim.task.TICKS == task.TICKS and rt.sim.task.WALL_NS == task.WALL_NS, 'clock mismatch')
    # Before the first permanent reservation, not after the first reset.
    deadline = monotonic()+600
    samples = []
    while len(samples) < 3:
        need(monotonic() < deadline, 'startup not admitted')
        need(not (store/'STOP').exists() and shutil.disk_usage(store).free > 20*2**30, 'stop or disk')
        mem = (ctypes.c_uint64*8)()
        mem[0] = ctypes.sizeof(mem)
        need(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)), 'memory unknown')
        if mem[2] > 11*2**30:
            samples.append(mem[2])
        else:
            samples.clear()
        if len(samples) < 3:
            sleep(3)
    print('admitted', *samples, flush=True)
    need(fresh(p, ticket, store) == root and plan.locked() == p, 'launch drift')
    rt.reserve(store, root.name)
    save(root/'issued.spent', ticket)
    doc = dict(release=digest(ticket), groups=[])

    lane = Lane(store, root, p)
    try:
        for i in ticket['groups']:
            screens, units = [], []
            for field in ('requests', 'keys'):
                if field == 'keys' and ref.screen(screens):
                    break
                for j, key in enumerate(p['groups'][i][field]):
                    primary = lane.admit('primary')
                    folder = rt.reserve(store, key)
                    save(folder/'issued.spent', key)
                    args = folder, i, j, None if field == 'requests' else screens[0]['start']
                    print('issued', i, field, j, flush=True)
                    one, m = primary.submit(rt.once, p['host'], execute, *args, None).result(timeout=240)
                    save(folder/'measured.json', m)
                    if field == 'requests':
                        screens.append(m)
                        continue
                    token = dict(motion=digest(m['motion']), commands=m['motion']['commands'])
                    verifier = lane.admit('verifier')
                    save(folder/'replay.spent', token)
                    two, v = verifier.submit(rt.once, p['host'], execute, *args, token).result(timeout=240)
                    need(one != two, 'shared replay process')
                    unit = dict(m, **v)
                    save(folder/'verified.json', unit)
                    units.append(unit)
                    print('verified', i, j, flush=True)
            doc['groups'].append(dict(index=i, screens=screens, units=units))
    finally:
        lane.close()
    result = plan.assess(p, ticket['phase'], doc)
    save(root/'evidence.json', doc)
    save(root/'result.json', result)
    print('complete', digest(doc))


def publish(p, ticket, store):
    root = store/('carry-'+digest(ticket))
    phase = ticket['phase']
    doc = read(root/'evidence.json')
    report = plan.assess(p, phase, doc)
    need(ticket == read(root/'issued.spent') and report == read(root/'result.json'), 'batch mismatch')
    for g in doc['groups']:
        spec = p['groups'][g['index']]
        for field, rows in [('requests', g['screens']), ('keys', g['units'])]:
            for j, row in enumerate(rows):
                key = spec[field][j]
                folder = store/key
                need(read(folder/'issued.spent') == key and
                     sha((folder/'input.bddl').read_bytes()) == spec['bddl'][j%4], 'issue mismatch')
                original = read(folder/'measured.json')
                if field == 'requests':
                    need(row == original, 'changed screen')
                    continue
                m = row['motion']
                need(read(folder/'verified.json') == row and original == {k: row[k] for k in ('motion', 'wall_ns')} and
                     read(folder/'replay.spent') == dict(motion=digest(m), commands=m['commands']) and
                     (folder/'applied.bin').stat().st_size == 280*28 and
                     sha((folder/'applied.bin').read_bytes()) == m['commands'], 'changed private original')
    lift.put(HERE/(phase+'.json.gz'), gzip.compress((canonical(doc)+'\n').encode('ascii'), mtime=0))
    save(HERE/(phase+'.seal.json'), dict(evidence=digest(doc), report=digest(report)))
    print('published', digest(plan.check(p, phase)))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--store', type=Path, required=True)
    cli.add_argument('--pin', required=True)
    how = cli.add_mutually_exclusive_group(required=True)
    for action in ('preflight', 'issue', 'publish'):
        how.add_argument('--'+action, choices=plan.PHASES)
    args = cli.parse_args()
    p = plan.locked()
    phase = args.preflight or args.issue or args.publish
    ticket = plan.release(p, phase)
    store = args.store.resolve(strict=True)
    need(digest(ticket) == args.pin and ticket == read(HERE/(phase+'.release.json')), 'invalid release pin')
    if args.preflight:
        fresh(p, ticket, store)
        print('unissued', len(ticket['groups'])*6, 'controls and', len(ticket['groups'])*4, 'screens')
    elif args.issue:
        run(p, ticket, store)
    else:
        publish(p, ticket, store)
