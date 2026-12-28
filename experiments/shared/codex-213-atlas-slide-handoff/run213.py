"""Headless physical controls only. Never provide the monitor or controller to a policy."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from itertools import product
import multiprocessing as mp
import os
from pathlib import Path
import sys
from threading import Event

import numpy as np

import card213 as card
from card213 import ARMS, HERE, encode, job, need, read, save, sha, slide
from native_reset import NEUTRAL, engine, seed
from vla_diag_rua_deadline import CommandWindow
sys.path.insert(0, str(HERE.parent/'codex-155-atlas-fixture-commissioning'))
import dev155 as base
import motion155 as osc


def initialize(root, plan):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and all(os.environ.get(k) == '1' for k in
         ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS')), 'single-thread CPU required')
    folder = root/f'process-{os.getpid()}'
    os.environ['NUMBA_CACHE_DIR'] = str(folder/'numba')
    base.stack(folder)
    need(card.locked() == plan, 'plan drift')


class Monitor:
    """Identify the support via static collision geoms actually touching each object at reset."""
    def __init__(self, env, j):
        self.env, self.j = env, j
        e, self.m, self.d = env.env, env.sim.model._model, env.sim.data._data
        m = self.m
        r, = e.robots
        names = [x+'_1' for x in j['items']]
        need(set(names) == set(e.objects_dict) and not e.fixtures_dict, 'extra body')
        self.ids = [int(e.obj_body_id[x]) for x in names]
        root = m.body(r.robot_model.root_body).id
        owners = {root:3, **{b:i for i,b in enumerate(self.ids)}}
        need(len(owners) == 4 and min(owners) > 0 and np.allclose(r.controller.output_max, [.05]*3+[.5]*3)
             and np.allclose(r.controller.output_min, [-.05]*3+[-.5]*3), 'robot or OSC contract')
        self.body = [-1]*m.nbody
        for k in range(1, m.nbody):
            self.body[k] = owners.get(k, self.body[m.body_parentid[k]])
        self.geom = [self.body[b] for b in m.geom_bodyid]
        self.finger = {m.geom(name).id:bit for key, bit in (('left_finger', 1), ('right_finger', 2))
                       for name in r.gripper.important_geoms[key]}
        need(set(self.finger.values()) == {1,2} and all(self.geom[g] == 3 for g in self.finger), 'fingers')
        self.root = root

    def state(self):
        s = np.asarray(self.env.get_sim_state(), dtype='<f8')
        need(np.isfinite(s).all() and not self.d.warning.number.any(), 'physics warning')
        return sha(s.tobytes())

    def links(self):
        touch = pads = 0
        table = [set() for _ in self.ids]
        inter = False
        for left, right in self.d.contact.geom[:self.d.ncon]:
            for g, h in ((left, right), (right, left)):
                a, b = self.geom[g], self.geom[h]
                if not 0 <= a < 3 or a == b:
                    continue
                if b == 3:
                    touch |= 1 << a
                    pads |= self.finger.get(h, 0) << (2*a)
                elif b >= 0:
                    inter = True
                elif self.m.body_weldid[self.m.geom_bodyid[h]] == 0:
                    table[a].add(int(h))
        return touch, pads, table, inter

    def nominal(self):
        return sum(1 << i for i, atom in enumerate(self.j['atoms']) if self.env.env._eval_predicate(atom))

    def reset(self):
        seed(self.j['seed'])
        self.env.env.reset()
        points, angles, history, supports = [], [], [], []
        contact = zone = False
        for t in range(1, 31):
            raw, _, _, _ = self.env.env.step(np.asarray(NEUTRAL))
            history.append(self.state())
            if t >= 20:
                touch, _, table, inter = self.links()
                contact |= bool(touch or inter)
                zone |= bool(self.nominal())
                supports.append(table)
                points.append(self.d.xpos[self.ids].copy())
                angles.append(self.d.xquat[self.ids].copy())
        self.supports = [set.intersection(*seq) for seq in zip(*supports, strict=True)]
        self.origin = points[-1]
        self.gravity = self.d.xmat[self.ids, 6:9].copy()
        need(all(x[0] > self.d.xpos[self.root, 0] for x in self.origin), 'unexpected base direction')
        self.time = float(self.d.time)
        delta = np.linalg.norm(np.array(points)-points[0], axis=-1)
        rot = np.array(angles)
        rot /= np.linalg.norm(rot, axis=-1, keepdims=True)
        deg = np.degrees(2*np.arccos(np.clip(abs((rot*rot[0]).sum(-1)), 0, 1)))
        handover = dict(reset=sha(encode(history)), surface=all(self.supports), contact=contact, initial_zone=zone,
                        shift_um=round(float(delta.max())*1e6), angle_mdeg=round(float(deg.max())*1000))
        return raw, handover

    def signals(self):
        touch, pads, table, _ = self.links()
        support = sum(1 << i for i,g in enumerate(table) if g & self.supports[i])
        xyz = self.d.xpos[self.ids]-self.origin
        cosine = (self.d.xmat[self.ids, 6:9]*self.gravity).sum(-1)
        tilt = np.degrees(np.arccos(np.clip(cosine, -1, 1)))
        data = np.column_stack((xyz*1e6, tilt*1000))
        need(np.isfinite(data).all(), 'invalid object poses')
        return np.rint(data).astype('int64').ravel().tolist()+[touch, pads, support, self.nominal()]

    def box(self, obj):
        # Privileged collision AABB, restricted to the initial pose. Never disclosed to a policy.
        points = []
        signs = np.array(list(product((-1., 1.), repeat=3)))
        for g, owner in enumerate(self.geom):
            if owner != obj or not (self.m.geom_contype[g] or self.m.geom_conaffinity[g]):
                continue
            a = self.m.geom_aabb[g]
            points.extend((a[:3]+signs*a[3:]) @ self.d.geom_xmat[g].reshape(3,3).T+self.d.geom_xpos[g])
        lo, hi = np.min(points, axis=0), np.max(points, axis=0)
        need(np.all(hi > lo) and .01 < hi[0]-lo[0] < .18, 'invalid geometry')
        return (lo+hi)/2, (hi-lo)/2


def controls(m):
    if m.j['arm'] < 0:
        for _ in range(slide.TICKS):
            yield np.array(NEUTRAL, dtype='<f4')
        return
    j, sign = slide.GOALS[m.j['arm']]
    centre, half = m.box(j)
    floor = centre[2]-half[2]
    face = centre[0]-sign*half[0]
    # Close the jaw along X in free space. Use the OUTSIDE of one finger, not a pinch.
    ori = max((osc.DOWN, osc.DOWN@np.diag([-1., -1., 1.])), key=lambda q:np.trace(q@base.tcp(m.env)[1].T))
    high, low = .205, .0125
    knots = ((45, -.066, high), (70, -.066, low), (90, -.032, low), (190, .084, low),
             (202, .084, low), (222, .034, low), (255, .034, high), (280, .034, high))
    t0, p0 = 0, base.tcp(m.env)[0]
    for t1, offset, z in knots:
        p1 = np.array([face+sign*offset, centre[1], floor+z])
        for t in range(t0+1, t1+1):
            p = p0+(p1-p0)*((t-t0)/(t1-t0))
            yield osc.command((p, ori, 1), base.tcp(m.env))
        t0, p0 = t1, p1


def execute(m, raw, start, replay):
    cmds, states, rows = [], [], []
    def advance(u):
        need(u.dtype == np.float32 and u.shape == (7,) and u.tobytes() == expected[len(cmds)].tobytes(),
             'changed OSC command')
        cmds.append(u.copy())
        result, _, _, _ = m.env.env.step(u.copy())
        states.append(m.state())
        rows.append(m.signals())
        return result
    host = CommandWindow(m.j['instruction'], raw, advance, budget=slide.TICKS, wall_ns=slide.WALL_NS)
    hybrid = replay is not None
    if hybrid:
        need(replay.dtype == np.float32 and replay.shape == (slide.TICKS, 7) and np.isfinite(replay).all()
             and np.max(abs(replay)) <= 1., 'bad tape')
        expected = replay
    else:
        source = controls(m)
        expected = []
    while host.tick < slide.TICKS:
        t = host.tick
        writer = 'skill' if hybrid and t == 130 else 'direct'
        n = 20 if writer == 'skill' else 1
        ticket = host.issue(writer, n, frame=t)
        if hybrid and t == 150:
            need(host.status(old) == reply and reply['writer'] == 'skill', 'missing return')
            try:
                host.submit(old, expected[t:t+1].tolist())
            except ValueError:
                pass
            else:
                raise ValueError('old writer can still act')
            need(len(cmds) == host.tick == 150 and host.status(ticket)['status'] == 'waiting', 'consumed new grant')
        if not hybrid:
            expected.append(next(source))
        reply = host.submit(ticket, [u.tolist() for u in expected[t:t+n]])
        need(reply == host.status(ticket) == dict(writer=writer, start=t, requested=n, status='completed',
             acknowledged=n, executed=n, wall_reached=False) and len(cmds) == host.tick == t+n, 'bad receipt')
        old = ticket
    status = host.availability()
    elapsed = slide.WALL_NS-status['wall_ns_left']
    need(0 < elapsed < slide.WALL_NS and not status['can_issue'] and status['physical_ticks_left'] == 0
         and len(host.grants) == int(hybrid), 'budget or grant drift')
    tape = np.stack(cmds).astype('<f4')
    slide.validate(rows)
    data = dict(reset=start['reset'], commands=sha(tape.tobytes()), states=sha(encode(states)), signals=rows,
                sim_us=round(float(m.d.time-m.time)*1e6))
    return data, tape, elapsed, host.grants


def session(root, i, arm, mode, approved=None):
    j, text = job(i, max(-1, arm))
    folder = root/('screen' if mode == 'screen' else j['key'])
    path = folder/'task.bddl'
    if mode == 'replay':
        need(read(folder/'attempt.json') == j['key'], 'unexpected original')
        save(folder/'replay.lock', j['key'])
    else:
        folder.mkdir()
        save(folder/'attempt.json', j['key'] if mode == 'direct' else 'reset-only')
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha(path.read_bytes()) == j['bddl'], 'task drift')
    from libero.libero.envs.bddl_utils import robosuite_parse_problem
    spec = robosuite_parse_problem(str(path))
    need(spec['goal_state'] == [j['atoms'][j['goal']]] and len(spec['regions']) == 7 and
         ' '.join(spec['language_instruction']) == j['instruction'] and
         spec['objects'] == {n:[n+'_1'] for n in j['items']}, 'native parse drift')
    env = engine(path, j['seed'])
    try:
        monitor = Monitor(env, j)
        raw, start = monitor.reset()
        if mode == 'screen':
            save(folder/'start.json', start)
            return os.getpid(), start
        need(encode(start) == encode(approved) and card.screen(start), 'unapproved or different start')
        if mode == 'direct':
            data, tape, direct, _ = execute(monitor, raw, start, None)
            with (folder/'tape.npy').open('xb') as f:
                np.save(f, tape, allow_pickle=False)
            result = dict(key=j['key'], motion=data, direct_ns=direct)
            save(folder/'primary.json', result)
        else:
            need(mode == 'replay', 'unknown operation')
            saved = np.load(folder/'tape.npy', allow_pickle=False)
            data, _, hybrid, grants = execute(monitor, raw, start, saved)
            need(encode(data) == encode(read(folder/'primary.json')['motion']), 'physical divergence')
            result = dict(replayed=sha(encode(data)), hybrid_ns=hybrid, grant=grants[0], stale_rejected=True)
            save(folder/'replayed.json', result)
        return os.getpid(), result
    finally:
        env.close()


def collect(root, plan, i, primary, verifier, halt):
    need(not halt.is_set(), 'stopped before reset')
    root.mkdir()
    _, start = primary.submit(session, root, i, -1, 'screen').result()
    doc = dict(plan=plan, index=i, screen=start, arms=[])
    print('reset', i, start, flush=True)
    if card.screen(start):
        for arm in ARMS:
            need(not halt.is_set(), 'stopped before action')
            pid, direct = primary.submit(session, root, i, arm, 'direct', start).result()
            cpu, replay = verifier.submit(session, root, i, arm, 'replay', start).result()
            need(cpu != pid, 'same process')
            entry = dict(**direct, **replay)
            result = card.check_arm(i, arm, start, entry)
            doc['arms'].append(entry)
            save(root/entry['key']/'verified.json', entry)
            print('verified', i, arm, None if result is None else (result['signed_end_um'], result['strict'],
                  result['contact_at_return']), flush=True)
    card.group(i, doc, plan)
    save(root/'group.json', doc)
    return doc


def lane(root, plan, indices, halt):
    cfg = dict(mp_context=mp.get_context('spawn'), max_workers=1, initializer=initialize, initargs=(root, plan))
    with ProcessPoolExecutor(**cfg) as primary, ProcessPoolExecutor(**cfg) as verifier:
        try:
            return {i:collect(root/str(i), plan, i, primary, verifier, halt) for i in indices}
        except BaseException:
            halt.set()
            raise


def run(root, pin):
    plan = card.locked()
    pilot = pin is None
    docs = []
    if not pilot:
        docs.append(read(HERE/'pilot.json.gz', pin))
        need(card.report(docs, True)['pilot_passed'], 'pilot failed')
    root.mkdir()
    save(root/'assignment.json', dict(plan=plan, pilot=pilot, pin=pin))
    halt = Event()
    if pilot:
        docs.append(lane(root, plan, [0], halt)[0])
    else:
        with ThreadPoolExecutor(max_workers=3) as workers:
            tasks = [workers.submit(lane, root, plan, range(k, 24, 3), halt) for k in (1, 2, 3)]
            results = {i:d for t in tasks for i,d in t.result().items()}
            docs.extend(results[i] for i in range(1, 24))
    result = card.report(docs, pilot)
    save(root/'verified.json', result)
    print('card', sha(encode(result)), result['counts'], flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root', type=Path)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--pilot', action='store_true')
    mode.add_argument('--pin')
    args = ap.parse_args()
    need(args.pilot or args.pin, 'pin required')
    raise RuntimeError("213 closed after the pilot; use card213.py --pilot")
