"""Trusted commissioning runner. No policy API, old scene bank, or automatic retries."""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from hashlib import sha256
import multiprocessing as mp
import os
from pathlib import Path
import sys
from threading import Event
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan367 import (ARMS, HERE, PHASES, ROOT, STACK, VIEWS, check_spec, encode, group, locked, need,
                     pin, read, save, task)
from audit367 import recount_group, report, screen, verify
import reset333 as platform


def profile():
    need(sys.platform == 'win32' and sys.version.split()[0] == '3.10.22' and sys.flags.isolated and
         sys.flags.dont_write_bytecode and Path.cwd().resolve() == ROOT and
         all(os.environ.get(k) == v for k,v in platform.SETTINGS.items()) and
         not {'MUJOCO_EGL_DEVICE_ID', 'PYOPENGL_PLATFORM', 'ATLAS_POLICY_DEVICE'} & set(os.environ),
         'need the registered isolated Windows CPU profile')


def initialize(root, plan):
    profile()
    need(plan == locked(), 'worker source drift')
    folder = root/f'worker-{os.getpid()}'
    folder.mkdir()
    os.environ.update(platform.environment(folder))
    sys.path[:0] = [str(HERE.parent/'codex-213-atlas-slide-handoff'), str(HERE.parent/'codex-031-atlas'), str(ROOT)]
    import native_reset
    need(native_reset.configure(folder) == STACK, 'version drift')
    import run213
    import robosuite
    need(not robosuite.macros.MUJOCO_GPU_RENDERING and hasattr(run213.Monitor, 'signals'), 'renderer mismatch')


def pictures(monitor, start):
    import numpy as np
    import mujoco as mj
    images = {}
    with mj.Renderer(monitor.m, height=256, width=256) as renderer:
        for name in VIEWS:
            renderer.update_scene(monitor.d, camera=name)
            rgb = renderer.render().copy()
            need(rgb.shape == (256, 256, 3) and rgb.dtype == np.uint8 and rgb.std() > 1, 'invalid image')
            images[name] = sha256(rgb.tobytes()).hexdigest()
            if name == 'agentview':
                renderer.enable_segmentation_rendering()
                mask = renderer.render().copy()
                renderer.disable_segmentation_rendering()
                need(mask.shape == (256, 256, 2) and mask.dtype == np.int32, 'bad segmentation')
                ids = mask[:, :, 0][mask[:, :, 1] == int(mj.mjtObj.mjOBJ_GEOM)]
                need(ids.size and min(ids) >= 0 and max(ids) < len(monitor.geom), 'invalid geometry id')
                owners = np.asarray(monitor.geom)[ids]
                pixels = [int((owners == i).sum()) for i in range(3)]
            need(monitor.state() == start['end'], 'renderer advanced physical state')
    return dict(start=start, rgb=images, pixels=pixels, mask=sha256(mask.tobytes()).hexdigest())


def commands(m, arm):
    import numpy as np
    from run213 import NEUTRAL, base, osc
    if arm == 'idle':
        for _ in range(task.TICKS):
            yield np.array(NEUTRAL, dtype='<f4')
        return
    j = ARMS.index(arm)
    gap = m.origin[1-j, 0]-m.origin[j, 0]
    sign = 1 if gap > 0 else -1
    centre, half = m.box(j)
    floor, face = centre[2]-half[2], centre[0]-sign*half[0]
    p0, current = base.tcp(m.env)
    ori = max((osc.DOWN, osc.DOWN@np.diag([-1., -1., 1.])), key=lambda q: np.trace(q@current.T))
    # Same outer finger clearance as 213. Measure from the settled pose, not BDDL.
    end = abs(gap)-.016
    high, low = .205, .0125
    knots = ((45, -.066, high), (70, -.066, low), (90, -.032, low), (190, end, low),
             (202, end, low), (222, end-.050, low), (255, end-.050, high), (280, end-.050, high))
    t0 = 0
    for t1, offset, z in knots:
        p1 = np.array([face+sign*offset, centre[1], floor+z])
        for t in range(t0+1, t1+1):
            p = p0+(p1-p0)*((t-t0)/(t1-t0))
            yield osc.command((p, ori, 1), base.tcp(m.env))
        t0, p0 = t1, p1


def execute(m, start, key, arm, tape):
    import numpy as np
    states, raw, rows, applied = [], sha256(), [], []
    t0 = perf_counter_ns()
    source = commands(m, arm) if tape is None else iter(tape)
    for t in range(1, task.TICKS+1):
        u = next(source)
        need(u.dtype == np.float32 and u.shape == (7,) and np.isfinite(u).all() and np.abs(u).max() <= 1,
             'invalid normalized command')
        need(perf_counter_ns()-t0 < task.WALL_NS, 'action after deadline')
        applied.append(u.copy())
        # BDDL reward/done is deliberately ignored. Never stop early on a nominal success.
        m.env.env.step(u.copy())
        need(abs((float(m.d.time)-m.time)*20-t) < 1e-6, 'physical step count changed')
        states.append(m.state())
        rows.append(m.signals())
        for a in (m.d.xpos[m.ids], m.d.xquat[m.ids], m.d.contact.geom[:m.d.ncon],
                  m.d.contact.pos[:m.d.ncon], m.d.contact.dist[:m.d.ncon]):
            raw.update(a.nbytes.to_bytes(8, 'little'))
            raw.update(a.tobytes())
    elapsed = perf_counter_ns()-t0
    need(0 < elapsed < task.WALL_NS, 'control wall budget expired')
    actions = np.stack(applied).astype('<f4')
    motion = dict(start=pin(start), key=key, states=pin(states), raw=raw.hexdigest(), signals=rows,
                  commands=sha256(actions.tobytes()).hexdigest(), sim_us=round((float(m.d.time)-m.time)*1e6))
    return motion, actions, elapsed


def session(folder, i, role, arm=None, approved=None, replay=False):
    import numpy as np
    from run213 import Monitor, engine
    job, text = task.generate(i, role)
    path = folder/'input.bddl'
    if not replay:
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha256(path.read_bytes()).hexdigest() == job['bddl'], 'task drift')
    env = engine(path, job['seed'])
    try:
        need(not env.env.use_camera_obs, 'implicit cameras')
        check_spec(job, env.env.parsed_problem)
        m = Monitor(env, job)
        _, state = m.reset()
        gap, side = m.origin[1, :2]-m.origin[0, :2]
        state.update(end=m.state(), gap_um=round(float(gap)*1e6), side_um=round(abs(float(side))*1e6))
        if arm is None:
            return pictures(m, state)
        need(encode(approved) == encode(state), 'control did not start at approved reset')
        key = group(i)['keys'][ARMS.index(arm)]
        need(role == int(arm == 'move-b') and read(folder/'control.spent') == key, 'wrong action key')
        if replay:
            need(read(folder/'replay.spent') == key, 'replay not issued')
            tape = np.load(folder/'actions.npy', allow_pickle=False)
            saved = read(folder/'measured.json')
            need(tape.dtype == np.float32 and tape.shape == (task.TICKS, 7) and
                 sha256(tape.tobytes()).hexdigest() == saved['motion']['commands'], 'changed action tape')
            motion, _, ns = execute(m, state, key, arm, tape)
            need(encode(motion) == encode(saved['motion']), 'raw or derived physical replay divergence')
            return os.getpid(), dict(replayed=pin(motion), replay_ns=ns)
        motion, actions, ns = execute(m, state, key, arm, None)
        with (folder/'actions.npy').open('xb') as f:
            np.save(f, actions, allow_pickle=False)
        record = dict(key=key, motion=motion, wall_ns=ns)
        save(folder/'measured.json', record)
        return os.getpid(), record
    finally:
        env.close()


def collect(root, i, primary, verifier, plan, stopped):
    need(not stopped.is_set() and locked() == plan, 'halt or plan drift')
    job = group(i)
    folder = root/str(i)
    folder.mkdir()
    doc = dict(index=i, plan=plan, screens=[], arms=[])
    for role in (0, 1):
        need(not stopped.is_set(), 'stopped before screen')
        unit = folder/f'role-{role}'
        unit.mkdir()
        save(unit/'screen.spent', job['requests'][role])
        shot = primary.submit(session, unit, i, role).result()
        save(unit/'screen.json', shot)
        doc['screens'].append(shot)
    exclusions = screen(doc['screens'])
    start = doc['screens'][0]['start']
    print('screen', i, exclusions, start['gap_um'], doc['screens'][0]['pixels'], flush=True)
    if not exclusions:
        for arm, key in zip(ARMS, job['keys'], strict=True):
            unit = folder/key
            unit.mkdir()
            args = (unit, i, int(arm == 'move-b'), arm, start)
            need(not stopped.is_set(), 'stopped before control')
            save(unit/'control.spent', key)
            pid, direct = primary.submit(session, *args).result()
            need(not stopped.is_set(), 'stopped before replay')
            save(unit/'replay.spent', key)
            cpu, replay = verifier.submit(session, *args, True).result()
            need(cpu != pid, 'non-independent verification')
            entry = dict(**direct, **replay)
            save(unit/'verified.json', entry)
            doc['arms'].append(entry)
            print('verified', i, arm, direct['wall_ns']//1000000, 'ms', flush=True)
    row = recount_group(doc, i, plan)
    save(folder/'verified.json', doc)
    print('group', i, row['status'], flush=True)
    return doc


def lane(root, indices, plan, stopped):
    opts = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=initialize, initargs=(root, plan))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as verifier:
        try:
            return {i:collect(root, i, primary, verifier, plan, stopped) for i in indices}
        except BaseException:
            stopped.set()
            raise


def dispatch(base, phase):
    plan = locked()
    need(base.is_absolute() and base.is_dir() and not base.is_relative_to(ROOT), 'external base required')
    pilot = None
    if phase == 'rest':
        _, summary = verify('pilot', plan)
        need(summary['paired_ids'], 'no reciprocal pilot')
        pilot = pin(summary)
    permit = dict(plan=plan, phase=phase, pilot=pilot)
    need(encode(read(HERE/'release.json')) == encode(permit), 'dispatch closed or unregistered')
    root = base/('MOR-367-'+phase+'-'+plan[:12])
    os.environ.update(platform.environment(root))
    for key in ('MUJOCO_EGL_DEVICE_ID', 'PYOPENGL_PLATFORM', 'ATLAS_POLICY_DEVICE'):
        os.environ.pop(key, None)
    profile()
    root.mkdir(exist_ok=False)
    save(root/'reserved.json', permit)
    stopped = Event()
    ids = PHASES[phase]
    n = 1 if phase == 'pilot' else 3
    with ThreadPoolExecutor(max_workers=n) as pool:
        running = [pool.submit(lane, root, ids[k::n], plan, stopped) for k in range(n)]
        docs = {i:d for future in running for i,d in future.result().items()}
    need(plan == locked(), 'final plan drift')
    result, _ = report([docs[i] for i in ids], ids, plan)
    save(root/'complete.json', result)
    print('sealed', pin(result), result['totals'], flush=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase', choices=list(PHASES))
    cli.add_argument('private_parent', type=Path)
    args = cli.parse_args()
    dispatch(args.private_parent.resolve(), args.phase)
