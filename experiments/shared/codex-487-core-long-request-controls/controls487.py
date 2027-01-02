"""Organizer-only counterfactual fixtures. Never a policy, trial score or reachability witness.

No camera. Restore the exact local handover before each branch. Only the two
contact sensitivity fixtures intersect a finger deliberately; these are static,
with mj_forward only, never stepped. All other controls use open-gripper holds.
"""
from __future__ import annotations
import argparse
import ctypes
from importlib.metadata import version
import itertools
import os
from pathlib import Path
import random
import shutil
import sys
from time import sleep, monotonic

sys.path.insert(0, str(Path(__file__).resolve().parent))
import long487 as h
from long487 import (OVEN, PLATES, A, B, WHITE, YELLOW, OV, REGION, LEFT, RIGHT,
                     check, digest, encode, HERE, ROOT)

CASES = ('untouched', 'full_a', 'full_b', 'b_first', 'b_second')
GROUPS = {'pilot': [0], 'remaining': [1,2,3,4]}
STACK = {'mujoco':'3.4.0','robosuite':'1.4.1','numpy':'1.24.3','bddl':'1.0.1'}
SCHEMA = 'long-request-fixture-v1'


def schedule(phase):
    return [(task, i) for task in (OVEN,PLATES) for i in GROUPS[phase]]


def plan(phase):
    h.static_files()
    inputs = ('long487.py','controls487.py','history.json')
    return dict(schema=SCHEMA, phase=phase, starts=schedule(phase), cases=CASES, stack=STACK,
                sources={k:digest((HERE/k).read_bytes().replace(b'\r\n',b'\n')) for k in inputs},
                application='manually placed fixtures only', hz=20, hold=40,
                sensitivity=[WHITE,YELLOW], policy_trials=0, score_import=False)


def pin(phase):
    return digest(encode(plan(phase)))


def expected(task, case):
    # Order: first A, second A, first B, second B. Oven shares the door predicate.
    full_a, full_b = case == 'full_a', case == 'full_b'
    close = case in ('full_a','full_b','b_second')
    return (full_a, close if task == OVEN else full_a, full_b or case == 'b_first',
            close if task == OVEN else full_b or case == 'b_second')


def trace_summary(trace):
    check(len(trace)==40 and all(type(v) is bool for v in trace), 'invalid trace')
    k = next((n for n in range(10,41) if all(trace[n-10:n])), None)
    return dict(strict=all(trace[-10:]), first=k,
                strict20=all(trace[k:k+20]) if k is not None and k<=20 else None)


def capacity(store, root, minimum=8):
    check(not (store/'STOP').exists() and not (root/'STOP').exists() and shutil.disk_usage(store).free > 20*2**30,
          'stop or storage')
    mem = (ctypes.c_uint64*8)()
    mem[0] = ctypes.sizeof(mem)
    check(sys.platform=='win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)), 'unknown memory')
    return mem[2] > minimum*2**30


def initialize(root):
    os.environ.update(CUDA_VISIBLE_DEVICES='', MUJOCO_GL='glfw', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
                      OMP_NUM_THREADS='1', NUMBA_NUM_THREADS='1', NUMEXPR_NUM_THREADS='1',
                      NUMBA_CACHE_DIR=str(root/'numba'), MPLCONFIGDIR=str(root/'mpl'), LIBERO_CONFIG_PATH=str(root))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    with (root/'config.yaml').open('x', encoding='utf8') as config:
        config.write('{}\n')
    sys.path[:0] = [str(ROOT), str(h.CORE)]
    import robosuite
    import auditable_verifier as judge
    check(not robosuite.macros.MUJOCO_GPU_RENDERING and not os.environ['CUDA_VISIBLE_DEVICES'], 'not CPU')
    return judge


def contacts(m, d):
    return {tuple(sorted((int(m.geom_bodyid[c.geom1]), int(m.geom_bodyid[c.geom2])))) for c in d.contact}


def atoms(m, d, task):
    """Independent of LIBERO predicates: compiled sites, hinge angle and collision body IDs."""
    import numpy as np
    def pos(name):
        return d.xpos[m.body(name+'_main').id]
    if task == OVEN:
        site = m.site(REGION).id
        delta = d.site_xmat[site].reshape(3,3)
        extent = np.abs([axis.dot(m.site_size[site]) for axis in delta])
        def inside(name):
            diff = pos(name)-d.site_xpos[site]
            return bool(np.all(diff < extent) and np.all(diff > -extent-[0,0,.01]))
        joint = m.joint(OV+'_microjoint').id
        close = bool(d.qpos[m.jnt_qposadr[joint]] > -.005)
        return (inside(YELLOW),close,inside(WHITE),close)
    links = contacts(m,d)
    def on(mug, plate):
        pair = tuple(sorted((m.body(mug+'_main').id, m.body(plate+'_main').id)))
        diff = pos(mug)-pos(plate)
        return bool(pair in links and diff[2]>=0 and diff[:2] @ diff[:2] < .03**2)
    return (on(WHITE,LEFT), on(YELLOW,RIGHT), on(YELLOW,LEFT), on(WHITE,RIGHT))


def collision_boxes(m, d, name):
    import numpy as np
    import mujoco
    bid = m.body(name+'_main').id
    signs = np.array(list(itertools.product((-1.,1.),repeat=3)))
    gids = [i for i in range(m.ngeom) if m.geom_bodyid[i]==bid and m.geom_group[i]==0]
    check(gids and all(m.geom_type[i]==mujoco.mjtGeom.mjGEOM_BOX for i in gids), 'unknown collision geometry')
    xyz = np.vstack([(signs*m.geom_size[i]) @ d.geom_xmat[i].reshape(3,3).T + d.geom_xpos[i] for i in gids])
    return gids, xyz.min(axis=0), xyz.max(axis=0)


def translate(m, d, item, delta):
    joint = m.joint(item+'_joint0').id
    q, v = int(m.jnt_qposadr[joint]), int(m.jnt_dofadr[joint])
    d.qpos[q:q+3] += delta
    d.qvel[v:v+6] = 0


def construct(m, d, task, case):
    import numpy as np
    if task==OVEN:
        if case in ('full_a','full_b','b_first'):
            item = YELLOW if case=='full_a' else WHITE
            _, lo, hi = collision_boxes(m,d,item)
            # Interior floor at z=.024 relative to fixture; keep a 5 mm drop.
            site = m.site(REGION).id
            rotation = d.site_xmat[site].reshape(3,3)
            check(np.allclose(rotation[2], [0,0,1], atol=1e-6), 'tilted fixture')
            point = d.site_xpos[site] + rotation @ [-.040, -.014, .024+.005-.096]
            centre = (lo+hi)/2
            centre[2] = lo[2]
            translate(m, d, item, point-centre)
        if case in ('full_a','full_b','b_second'):
            joint = m.joint(OV+'_microjoint').id
            d.qpos[m.jnt_qposadr[joint]] = 0
            d.qvel[m.jnt_dofadr[joint]] = 0
    else:
        for item, plate in {'untouched':[], 'full_a':[(WHITE,LEFT),(YELLOW,RIGHT)],
                            'full_b':[(YELLOW,LEFT),(WHITE,RIGHT)], 'b_first':[(YELLOW,LEFT)],
                            'b_second':[(WHITE,RIGHT)]}[case]:
            _, lo, _ = collision_boxes(m,d,item)
            _, _, hi = collision_boxes(m,d,plate)
            delta = np.array(d.xpos[m.body(plate+'_main').id] - d.xpos[m.body(item+'_main').id])
            delta[2] = hi[2]+.005-lo[2]
            translate(m,d,item,delta)


def sensitivity(env, judge, mug):
    """An artificial intersection at one instant, never integrated or counted as success."""
    m,d = env.sim.model._model,env.sim.data._data
    monitor = judge.FourSuiteFingerMonitor(env, ordered_candidates=[mug])
    gid = collision_boxes(m,d,mug)[0][0]
    finger = min(monitor.finger_geoms)
    before = float(d.time)
    translate(m,d,mug,d.geom_xpos[finger]-d.geom_xpos[gid])
    env.sim.forward()
    actual = monitor.observe(1)[0]
    raw = [c for c in d.contact if {int(c.geom1), int(c.geom2)} == {gid,finger}]
    check(float(d.time)==before, 'static control advanced')
    return dict(raw=bool(raw), detected=bool(actual.get(mug,0) & monitor.finger_geoms[finger]), advanced=False)


def control(env, judge, task, case, x, y, check_resources):
    import numpy as np
    m,d = env.sim.model._model,env.sim.data._data
    construct(m,d,task,case)
    env.sim.forward()
    judge.check_sim_healthy(env)
    monitor = judge.FourSuiteFingerMonitor(env,ordered_candidates=y['primary_targets'])
    check(all(monitor.body_to_instance[m.body(name+'_main').id]==name for name in (WHITE,YELLOW)), 'unmonitored mug')
    start = float(d.time)
    flags, native, contact, positions = [], [], [], []
    evidence = []
    for i in range(40):
        check_resources()
        env.step(judge.ZERO_OPEN_ACTION.copy())
        env.sim.forward()
        judge.check_sim_healthy(env)
        check(abs(d.time-start-(i+1)*.05)<1e-8, 'clock mismatch')
        row = tuple(judge.eval_predicate_conjunction(env,[p]) for ep in (x,y) for p in ep['goal_predicates'])
        check(row == atoms(m,d,task), 'independent predicate mismatch')
        native.append(bool(env.check_success()))
        check(native[-1]==all(row[:2]) and all(row[2:])==judge.eval_predicate_conjunction(env,y['goal_predicates']),
              'conjunction or native mismatch')
        flags.append(row)
        contact.append(monitor.observe(i+1)[0])
        positions.append([d.xpos[m.body(name+'_main').id].copy() for name in (WHITE,YELLOW)])
        evidence.append(judge.state_sha256(env.get_sim_state()))
    b_flags = [all(r[2:]) for r in flags]
    sc = judge.score_episode_events(b_flags, contact, primary_targets=y['primary_targets'],
                                    allowed_receivers=y['allowed_receivers'],shortcut_goal_met=native)
    def scored(seq):
        return trace_summary([v and not c for v,c in zip(seq,contact,strict=True)])
    a, b = scored(native), scored(b_flags)
    check((a['strict'],b['strict'],b['first'],b['strict20']) ==
          (sc['shortcut_strict'],sc['strict'],sc['strict_first'],sc['strict20']), 'window mismatch')
    xyz = np.array(positions[-10:])
    drift = np.linalg.norm(xyz-xyz[0],axis=-1).max()
    def word(seq):
        return ''.join(str(int(v)) for v in seq)
    return dict(atoms=[word(col) for col in zip(*flags)], native=word(native), contact=word(map(bool,contact)),
                a=a, b=b, drift_um=round(1e6*float(drift)), trace=digest(encode(evidence)),
                correct_tail=all(r==expected(task,case) for r in flags[-10:]),
                terminal_matches=bool(a['strict']==(case=='full_a') and b['strict']==(case=='full_b')))


def save(path,data):
    with path.open('xb') as out:
        out.write(encode(data)+b'\n')


def run(store, phase, grant):
    check(sys.version.split()[0]=='3.10.22' and sys.flags.isolated and sys.flags.dont_write_bytecode and
          all(version(k)==v for k,v in STACK.items()) and Path.cwd().resolve()==ROOT, 'wrong stack')
    check(grant == pin(phase), 'unregistered inputs')
    targets = schedule(phase)
    eps = h.audit486.raw_inputs()[0]
    sources = {task:h.source(task,eps) for task in h.SOURCES}
    root = store/('judge487-'+phase)
    def ticket(task,i):
        return store/('fixture487-'+digest(encode([SCHEMA, task, i])))
    check(not root.exists() and not any(ticket(*key).exists() for key in targets), 'already reserved')
    ready, cut = 0, monotonic()+300
    while ready<3:
        check(monotonic()<cut, 'admission timeout')
        ready = ready+1 if capacity(store,root,11) else 0
        if ready<3:
            sleep(3)
    root.mkdir()
    save(root/'plan.json', plan(phase))
    judge = initialize(root)
    import numpy as np
    results = []
    def admitted():
        check(capacity(store,root), 'stopped or low memory')
    for task, i in targets:
        admitted()
        check(pin(phase)==grant and capacity(store,root,8.8), 'resource or input drift')
        path, rows, init = sources[task]
        x,y = rows[A,i],rows[B,i]
        save(ticket(task,i), [grant,task,i])  # remains spent after any error
        print('issued',task,i,flush=True)
        random.seed(x['seed'])
        np.random.seed(x['seed'])
        env = judge.make_deterministic_env(path, use_camera=False)
        try:
            base = None
            record = dict(task=task, slot=i, cases={}, sensor={})
            for case in (*CASES,WHITE,YELLOW):
                admitted()
                _, state = judge.reset_and_handover(env,np.asarray(init[i]), seed=x['seed'],goal_predicates=x['goal_predicates'])
                if base is None:
                    base = state
                check(state==base and not judge.eval_predicate_conjunction(env,y['goal_predicates']), 'different handover')
                if case in CASES:
                    record['cases'][case] = control(env,judge,task,case,x,y,admitted)
                else:
                    record['sensor'][case] = sensitivity(env,judge,case)
            record['handover'] = base
            save(root/f'{task}_{i}.json',record)
            results.append(record)
        finally:
            env.close()
        print('closed',task,i,flush=True)
    check(grant==pin(phase), 'source drift')
    out = dict(grant=grant, phase=phase, rows=results)
    save(root/'complete.json',out)
    print('complete',digest(encode(out)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('phase',choices=GROUPS)
    cli.add_argument('--store',type=Path)
    cli.add_argument('--issue')
    args = cli.parse_args()
    if args.store is None and args.issue is None:
        print(pin(args.phase))
    else:
        check(args.store is not None and args.issue is not None, 'missing issue parameters')
        run(args.store.resolve(strict=True), args.phase, args.issue)
