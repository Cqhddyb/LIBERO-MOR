"""Trusted local execution of one frozen lift batch. All reservations are permanent."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager, ExitStack
import gc
from hashlib import sha256
import multiprocessing as mp
import os
from time import perf_counter_ns

import vla_diag_rua_lift as host
from vla_diag_rua_lift import task, ref, view, need, canonical, digest, pairs, read, save, sha, source
import control438 as physical
import vla_diag_pair_runtime as rt


def files_ok(plan, upper, skill, asset):
    actor = plan['actor']
    need(source(upper) == actor['upper'] and (source(skill) if skill else None) == actor['skill'] and
         (asset is None or sha(asset.read_bytes()) == actor['config']), 'changed participant or asset')


def preflight(cat, plan, pin, store, upper, skill, asset=None):
    host.check_plan(cat, plan, pin)
    files_ok(plan, upper, skill, asset)
    root = store.resolve(strict=True)
    need(root.is_dir() and not root.is_relative_to(ref.ROOT), 'private permanent ledger required')
    physical.resources(root)
    paths = [root/('batch-'+pin), *[root/j['key'] for j in plan['jobs']]]
    need(not any(f.exists() or f.is_symlink() for f in paths), 'reserved or attempted; never retry')
    print('unissued', len(plan['jobs']), pin, flush=True)
    return root


class Witness:
    """Only inspect the first actual capture of each camera. Do not trigger another read."""
    def __init__(self, camera, job, expected):
        self.inner, self.job = camera, job
        self.screen = camera.screen
        self.reference = view.project(expected)
        need(self.reference['screen'] == job['screen'], 'wrong reference')
        self.payload, self.receipt = {}, None

    def capture(self, name):
        if self.receipt is not None:
            need(self.receipt['admitted'], 'capture after refusal')
            return self.inner.capture(name)
        try:
            need(name == view.CAMERAS[len(self.payload)], 'unexpected initial read')
            rgb = self.inner.capture(name)
            self.payload[('front', 'wrist')[len(self.payload)]] = view.image_hash(rgb)
        except BaseException:
            self.receipt = view.explain(self.job['key'], self.reference, view.project(self.screen), 'read_failed', None)
            raise
        if len(self.payload) == 2:
            self.receipt = view.explain(self.job['key'], self.reference, view.project(self.screen), 'returned', self.payload)
            need(self.receipt['admitted'], 'first capture refused')
        return rgb


@contextmanager
def scene(folder, s, job, replay):
    from run213 import engine
    need(folder.name == job['key'] == read(folder/'issued.spent'), 'not issued')
    meta, text = task.generate(s['index'], job['role'])
    path = folder/'input.bddl'
    if not replay:
        physical.put(path, text.encode())
    need(sha(path.read_bytes()) == meta['bddl'] == job['bddl'] and meta['request'] == job['request'] and
         meta['seed'] == job['seed'], 'wrong task')
    env = engine(path, meta['seed'])
    try:
        ref.ref.check_spec(meta, env.env.parsed_problem)
        need(not env.env.use_camera_obs and env.env.action_dim == 7, 'unexpected I/O')
        m, start, obs = physical.monitor(env, meta)
        if canonical(start) != canonical(s['screen']['start']):
            if not replay:
                receipt = view.explain(job['key'], view.project(s['screen']), view.project(dict(start=start)),
                                       'freeze_failed', None)
                save(folder/'first.json', receipt)
            raise ValueError('unmatched initial state')
        yield m, start, obs, meta['instruction']
    finally:
        env.close()


class Capture:
    def __init__(self, m, chunk):
        self.m, self.h = m, chunk
        self.states, self.signals, self.blocks = [], [], []
        self.raw, self.segment, self.actions = sha256(), sha256(), []

    def step(self, cmd):
        import numpy as np
        m = self.m
        need(cmd.dtype == np.float32 and cmd.shape == (7,) and np.isfinite(cmd).all() and np.abs(cmd).max() <= 1,
             'invalid actuator command')
        self.actions.append(cmd.astype('<f4', copy=False).tobytes())
        obs, _, _, _ = m.env.env.step(cmd.copy())
        self.states.append(m.state())
        need(abs((float(m.d.time)-m.time)*20-len(self.states)) < 1e-6, 'physical clock drift')
        self.signals.append(m.signals())
        for a in (m.d.xpos[m.ids], m.d.xquat[m.ids], m.d.contact.geom[:m.d.ncon],
                  m.d.contact.pos[:m.d.ncon], m.d.contact.dist[:m.d.ncon]):
            data = a.nbytes.to_bytes(8, 'little')+a.tobytes()
            self.raw.update(data)
            self.segment.update(data)
        if len(self.states) % self.h == 0:
            group = self.actions[-self.h:]
            self.blocks.append(dict(applied=sha(b''.join(group)), axes=sha(b''.join(a[:24] for a in group)),
                                    grip=sha(b''.join(a[24:] for a in group)), state=digest(self.states[-self.h:]),
                                    contacts=self.segment.hexdigest()))
            self.segment = sha256()
        return obs

    def result(self):
        need(len(self.states) == task.TICKS == len(self.blocks)*self.h, 'missing ticks')
        return dict(commands=sha(b''.join(self.actions)), states=digest(self.states), raw=self.raw.hexdigest())


def measure(folder, s, job, actor, upper, skill):
    import mujoco as mj
    with scene(folder, s, job, False) as (m, start, obs, text), ExitStack() as stack:
        record = Capture(m, actor['chunk'])
        renderer = stack.enter_context(mj.Renderer(m.m, height=256, width=256))
        cameras = Witness(rt.Cameras(m, renderer, start), job, s['screen'])
        up = stack.enter_context(rt.peer(upper, actor['upper'], actor['chunk']))
        low = stack.enter_context(rt.peer(skill, actor['skill'], actor['chunk'])) if skill else None
        try:
            tape, wall, trace = rt.control(s, obs, record.step, cameras, text, actor, up, low)
        finally:
            if cameras.receipt is not None:
                save(folder/'first.json', cameras.receipt)
        elapsed = round((float(m.d.time)-m.time)*1e6)
    need(b''.join(record.actions) == tape, 'different delivered tape')
    physical.put(folder/'applied.bin', tape)
    trace.update(screen=digest(cameras.screen), **record.result())
    wait = sum(b['upper_ns']+b['skill_ns'] for b in trace['blocks'])
    row = pairs.record(job, screen=cameras.screen, signals=record.signals, sim_us=elapsed, wall_ns=wall, wait_ns=wait)
    return dict(record=row, trace=trace, blocks=record.blocks, first=cameras.receipt)


def replay(folder, s, job, chunk, expected):
    import numpy as np
    need(read(folder/'replay.spent') == expected, 'no replay permit')
    tape = (folder/'applied.bin').read_bytes()
    need(sha(tape) == expected['commands'], 'changed tape')
    commands = np.frombuffer(tape, dtype='<f4').reshape(task.TICKS, 7)
    with scene(folder, s, job, True) as (m, start, _, _):
        cap = Capture(m, chunk)
        then = perf_counter_ns()
        for u in commands:
            need(perf_counter_ns()-then < task.WALL_NS, 'replay expired')
            cap.step(u)
        ns = perf_counter_ns()-then
        motion = dict(start=digest(start), key=job['key'], signals=cap.signals,
                      sim_us=round((float(m.d.time)-m.time)*1e6), delivered=[b['applied'] for b in cap.blocks],
                      **cap.result())
    proof = digest([digest(motion), cap.blocks])
    need(ns < task.WALL_NS and expected['attested'] == proof, 'independent no-render replay mismatch')
    return dict(replayed=digest(motion), replay_ns=ns, attested=proof)


def invoke(pin, fn, *args):
    need(host.host_pin() == pin, 'worker source drift')
    gc.collect()
    try:
        return os.getpid(), fn(*args)
    finally:
        gc.collect()


def replay_token(s, u):
    motion = host.contact.host.motion(s, u['record'], u['trace'])
    return dict(commands=u['trace']['commands'], attested=digest([digest(motion), u['blocks']]))


def dispatch(cat, plan, pin, store, upper, skill, asset=None):
    store = preflight(cat, plan, pin, store, upper, skill, asset)
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k, None)
    rt.sim.profile()
    starts = {s['id']:s for s in cat['starts']}
    actor = plan['actor']
    batch = rt.reserve(store, 'batch-'+pin)
    save(batch/'plan.json', plan)
    folders = [rt.reserve(store, j['key']) for j in plan['jobs']]
    evidence = dict(plan=pin, units=[])

    def guard():
        physical.resources(store)
        files_ok(plan, upper, skill, asset)
        need(not (batch/'STOP').exists() and host.host_pin() == plan['host'], 'manual stop or drift')

    opts = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=rt.sim.initialize,
                initargs=(batch, rt.sim.locked()))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as secondary:
        for folder, job in zip(folders, plan['jobs'], strict=True):
            s = starts[job['quartet']]
            guard()
            save(folder/'issued.spent', job['key'])
            print('issued', job['quartet'], job['role'], flush=True)
            args = folder, s, job
            one, u = primary.submit(invoke, plan['host'], measure, *args, actor, upper, skill).result(timeout=480)
            save(folder/'measured.json', u)
            guard()
            token = replay_token(s, u)
            save(folder/'replay.spent', token)
            two, back = secondary.submit(invoke, plan['host'], replay, *args, actor['chunk'], token).result(timeout=240)
            need(two != one, 'same replay process')
            u['attested'] = back.pop('attested')
            u['trace'].update(back)
            save(folder/'verified.json', u)
            evidence['units'].append(u)
            print('verified', job['quartet'], job['role'], flush=True)
    seal = digest(evidence)
    result = host.verify(cat, plan, pin, evidence, seal)
    save(batch/'evidence.json', evidence)
    save(batch/'report.json', result)
    print('closed', pin, seal, flush=True)
