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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lift438 as plan
from lift438 import HERE, ROOT, task, need, canonical, digest, read, save, source, ref
from vla_diag_pair_host import sha


def resources(store):
    mem = (ctypes.c_uint64*8)()
    mem[0] = ctypes.sizeof(mem)
    need(sys.platform == 'win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)) and
         mem[2] > 8*2**30 and shutil.disk_usage(store).free > 20*2**30 and not (store/'STOP').exists(),
         'stopped or insufficient capacity')


def put(path, data):
    with path.open('xb') as f:
        f.write(data)


def orientation(m, current, close_x):
    """Read pad separation in the *site* frame; the hand body has a different frame."""
    import numpy as np
    from run213 import osc
    pads = [k for k in m.finger if (m.m.geom(k).name or '').endswith('_pad_collision')]
    need(len(pads) == 2, 'unknown pads')
    axis = current.T @ (m.d.geom_xpos[pads[0]]-m.d.geom_xpos[pads[1]])
    need(abs(axis[2]) < 1e-5 and .02 < np.linalg.norm(axis) < .12, 'unknown finger axis')
    axis[2] = 0
    axis /= np.linalg.norm(axis)
    local = np.column_stack((axis, np.cross(osc.Z, axis), osc.Z))
    dest = np.array([1., 0., 0.] if close_x else [0., 1., 0.])
    choices = [np.column_stack((v, np.cross(-osc.Z, v), -osc.Z)) @ local.T for v in (dest, -dest)]
    return max(choices, key=lambda q: np.trace(q @ current.T))


def commands(m, role):
    from run213 import base, osc
    centre, half = m.box(role//2)
    h = 2*half[2]
    need(.01 < h < .16 and .01 < 2*min(half[:2]) < .13, 'unsupported box')
    grasp = centre.copy()
    grasp[2] += (.0125 if h < .04 else h-.027)-half[2]
    start, current = base.tcp(m.env)
    rot = orientation(m, current, 2*half[0]+.005 < 2*half[1])
    top = m.top+.13-grasp[2]
    lift = task.HEIGHTS[role%2]/1000
    # Interpolate the vertical path, not the object; the gripper must carry the load.
    knots = ((42, top, -1), (75, 0., -1), (82, 0., -1), (103, 0., 1), (138, lift, 1),
             (174, lift, 1), (209, .003, 1), (216, .003, 1), (230, .003, -1), (258, top, -1), (280, top, -1))
    before = 0
    for end, dz, grip in knots:
        target = grasp+osc.Z*dz
        for tick in range(before+1, end+1):
            xyz = start+(target-start)*((tick-before)/(end-before))
            yield osc.command((xyz, rot, grip), base.tcp(m.env))
        before, start = end, target


def monitor(env, job):
    import numpy as np
    from run213 import Monitor, base

    class Lift(Monitor):
        def signals(self):
            touch, pads, table, inter = self.links()
            support = sum(1 << i for i, s in enumerate(table) if s & self.supports[i])
            xyz = self.d.xpos[self.ids]-self.origin
            rot = self.d.xquat[self.ids]
            denom = np.linalg.norm(rot, axis=-1)*np.linalg.norm(self.q0, axis=-1)
            cosine = abs((rot*self.q0).sum(-1))/denom
            angle = np.degrees(2*np.arccos(np.clip(cosine, 0, 1)))
            data = np.column_stack((xyz*1e6, angle*1000))
            need(np.isfinite(data).all(), 'non-finite pose')
            z = round(float(base.tcp(self.env)[0][2]-self.top)*1e6)
            return np.rint(data).astype('int64').ravel().tolist()+[touch, pads, support, self.nominal(), int(inter), z]

    m = Lift(env, job)
    raw, start = m.reset()
    m.q0 = m.d.xquat[m.ids].copy()
    m.top = max(sum(m.box(j))[2] for j in range(3))
    start.update(end=m.state())
    return m, start, raw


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
        put(path, text.encode())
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
            tape = rt.sim.commands(m, 'idle') if arm == 4 else commands(m, arm)
        motion, applied, elapsed = rt.sim.execute(m, start, key, plan.ARMS[arm], tape)
        if token is None:
            put(folder/'applied.bin', applied.tobytes())
            return dict(motion=motion, wall_ns=elapsed)
        need(digest(motion) == token['motion'] and applied.tobytes() == raw, 'independent replay mismatch')
        return dict(replayed=digest(motion), replay_ns=elapsed)
    finally:
        env.close()


def fresh(p, ticket, store):
    resources(store)
    root = store/('lift-'+digest(ticket))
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
    opts = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=rt.sim.initialize,
                initargs=(root, rt.sim.locked()))
    rt.reserve(store, root.name)
    save(root/'issued.spent', ticket)
    doc = dict(release=digest(ticket), groups=[])

    def guard():
        resources(store)
        need(all(source(ROOT/name) == pin for name, pin in p['sources'].items()), 'source drift')

    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as verifier:
        for i in ticket['groups']:
            screens, units = [], []
            for field in ('requests', 'keys'):
                if field == 'keys' and ref.screen(screens):
                    break
                for j, key in enumerate(p['groups'][i][field]):
                    guard()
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
                    guard()
                    save(folder/'replay.spent', token)
                    two, v = verifier.submit(rt.once, p['host'], execute, *args, token).result(timeout=240)
                    need(one != two, 'shared replay process')
                    unit = dict(m, **v)
                    save(folder/'verified.json', unit)
                    units.append(unit)
                    print('verified', i, j, flush=True)
            doc['groups'].append(dict(index=i, screens=screens, units=units))
    result = plan.assess(p, ticket['phase'], doc)
    save(root/'evidence.json', doc)
    save(root/'result.json', result)
    print('complete', digest(doc))


def publish(p, ticket, store):
    root = store/('lift-'+digest(ticket))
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
    put(HERE/(phase+'.json.gz'), gzip.compress((canonical(doc)+'\n').encode('ascii'), mtime=0))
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
        print('unissued', len(ticket['groups'])*5, 'controls and', len(ticket['groups'])*4, 'screens')
    elif args.issue:
        run(p, ticket, store)
    else:
        publish(p, ticket, store)
