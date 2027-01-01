"""Trusted single-lane carry runtime. Shares the continuous command and camera contracts."""
from contextlib import contextmanager, ExitStack
import ctypes
import gc
import os
from time import perf_counter_ns, sleep

import vla_diag_rua_carry as host
from vla_diag_rua_carry import task, ref, need, canonical, digest, read, save
from vla_diag_rua_lift_runtime import (Capture, Witness, files_ok, pairs, physical, replay_token,
                                       rt, sha, view)
import control475 as carry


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
        m, start, obs = carry.monitor(env, meta)
        if canonical(start) != canonical(s['screen']['start']):
            if not replay:
                receipt = view.explain(job['key'], view.project(s['screen']), view.project(dict(start=start)),
                                       'freeze_failed', None)
                save(folder/'first.json', receipt)
            raise ValueError('unmatched initial state')
        yield m, start, obs, meta['instruction']
    finally:
        env.close()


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


def dispatch(cat, plan, pin, store, upper, skill, asset=None):
    store = preflight(cat, plan, pin, store, upper, skill, asset)
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k, None)
    rt.sim.profile()
    starts = {s['id']:s for s in cat['starts']}
    actor = plan['actor']
    for n in range(3):
        if n:
            sleep(3)
        mem = (ctypes.c_uint64*8)()
        mem[0] = ctypes.sizeof(mem)
        need(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)) and mem[2] > 11*2**30,
             'insufficient memory before issuance')
        physical.resources(store)
    need(task.TICKS == rt.sim.task.TICKS == 280 and task.WALL_NS == rt.sim.task.WALL_NS, 'clock drift')
    host.check_plan(cat, plan, pin)
    files_ok(plan, upper, skill, asset)
    batch = rt.reserve(store, 'batch-'+pin)
    save(batch/'plan.json', plan)
    folders = [rt.reserve(store, j['key']) for j in plan['jobs']]
    evidence = dict(plan=pin, units=[])

    def guard():
        physical.resources(store)
        files_ok(plan, upper, skill, asset)
        need(not (batch/'STOP').exists() and host.host_pin() == plan['host'], 'manual stop or drift')

    lane = carry.Lane(store, batch, ref.locked())
    try:
        for folder, job in zip(folders, plan['jobs'], strict=True):
            s = starts[job['quartet']]
            primary = lane.admit('primary')
            guard()
            save(folder/'issued.spent', job['key'])
            print('issued', job['quartet'], job['role'], flush=True)
            args = folder, s, job
            one, u = primary.submit(invoke, plan['host'], measure, *args, actor, upper, skill).result(timeout=480)
            save(folder/'measured.json', u)
            secondary = lane.admit('replay')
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
    finally:
        lane.close()
    seal = digest(evidence)
    result = host.verify(cat, plan, pin, evidence, seal)
    save(batch/'evidence.json', evidence)
    save(batch/'report.json', result)
    print('closed', pin, seal, flush=True)
