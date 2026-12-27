"""Issue one quartet at a time. A separate CPU worker pool follows the saved commands, not a controller."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing as mp
import os
from pathlib import Path

import numpy as np

import check156 as c
from check156 import CONTROL, HERE, N, PART, dev, encode, g, geom, need, r, read, save, sha


def initialize(root, mode):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and
         all(os.environ.get(k) == '1' for k in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS')),
         'single-threaded CPU workers required')
    folder = root/(mode+'-'+str(os.getpid()))
    os.environ['NUMBA_CACHE_DIR'] = str(folder/'numba')
    dev.stack(folder)
    c.locked()


def plan(op, s, row, start):
    module = r.CASES[CONTROL[op]][0]
    waypoints = list(module.targets(op, s.side, row, start))
    need(len(waypoints) == PART, 'not a full skill')
    return waypoints


def trajectory(i, env, row, replay):
    s, pair, ops, job = c.trial(i)
    marks = dev.landmarks(env, row)
    edges = r.internal(env, row)
    initial = dict(row, marks=marks)
    if replay is None:
        targets = plan(ops[0], s, initial, dev.tcp(env)[0])
    else:
        need(replay.shape == (N, 7) and replay.dtype == np.float32 and
             np.isfinite(replay).all() and np.abs(replay).max() <= 1, 'invalid command tape')
    states, joints = [], []

    def choose(t):
        if 0 < t <= PART:
            # The preceding sample is read before issuing the next command.
            states.append(sha(np.asarray(env.get_sim_state(), dtype='<f8').tobytes()))
            joints.append(env.sim.data._data.qpos[row['state']['joints']].copy())
        if replay is not None:
            return replay[t].copy()
        tcp = dev.tcp(env)
        if t == PART:
            if len(ops) == 1:
                targets.extend([targets[-1]]*PART)
            else:
                targets.extend(plan(ops[1], s, initial, tcp[0]))
        return r.motion.command(targets[t], tcp)

    actions, motion = r.trace(env, s, pair, ops, row, N, choose)
    need(len(states) == len(joints) == PART, 'incomplete prefix')
    first = dict(states=sha(encode(states)), joints=sha(np.array(joints, dtype='<f8').tobytes()),
                 commands=sha(actions[:PART].astype('<f4').tobytes()))
    body = dict(motion=motion, prefix=first, marks=sha(encode(marks)), internal=edges)
    return actions, body


def worker(root, i, replay):
    s, _, ops, job = c.trial(i)
    folder = root/job['key']
    if replay:
        need(read(folder/'attempt.json') == job, 'unregistered replay')
        recorded = read(folder/'primary.json')
        tape = np.load(folder/'commands.npy', allow_pickle=False)
    else:
        folder.mkdir()
        save(folder/'attempt.json', job)
        tape = None
    stage = folder/('replay' if replay else 'primary')
    stage.mkdir()
    env, row = geom.reset(s, ops, stage, None)
    try:
        need(sha(encode(row)) == job['reset'], 'reset must be identical to the original CPU gate')
        actions, body = trajectory(i, env, row, tape)
    finally:
        env.close()
        del env
        gc.collect()
    if replay:
        need(np.array_equal(tape, actions) and encode(body) == encode(recorded), 'independent motion mismatch')
        result = dict(key=job['key'], body=recorded, replay=sha(encode([job['key'], body])))
        c.check(i, result)
        save(folder/'receipt.json', result)
        return os.getpid(), result
    with (folder/'commands.npy').open('xb') as f:
        np.save(f, actions, allow_pickle=False)
    save(folder/'primary.json', body)
    return os.getpid(), sha(encode(body))


def batches(pool, root, group, replay):
    launched = [pool.submit(worker, root, 4*group+n, replay) for n in range(4)]
    return list(zip(*(task.result() for task in launched), strict=True))


STOP_REASON = '156 permanently closed after a physics warning; use check156.py, not a new dispatch'


def run(root, pilot, pin):
    if STOP_REASON:
        raise RuntimeError(STOP_REASON)
    c.locked()
    if pilot:
        need(pin is None, 'pilot does not use a release pin')
        positions = [0]
        earlier = []
    else:
        earlier = read(HERE/'pilot.json')
        need(c.report(earlier, pilot=True)['rows_sha256'] == pin, 'unverified pilot')
        positions = range(1, 12)
    root.mkdir(parents=True)
    save(root/'release.json', dict(groups=list(positions), pilot=pin, plan=sha(encode(c.locked()))))
    config = dict(max_workers=4, mp_context=mp.get_context('spawn'), initializer=initialize)
    collected = []
    with ProcessPoolExecutor(**config, initargs=(root, 'act')) as act, \
         ProcessPoolExecutor(**config, initargs=(root, 'verify')) as verify:
        for k in positions:
            pids, primary = batches(act, root, k, False)
            print('measured', k, flush=True)
            other, rows = batches(verify, root, k, True)
            need(set(pids).isdisjoint(other) and list(primary) == [sha(encode(x['body'])) for x in rows],
                 'replay must be independent and complete')
            result = c.quartet(k, rows)
            save(root/f'group-{k}.json', rows)
            collected.extend(rows)
            print('paired', k, [x['witness'] for x in result['scores']], sha(encode(rows)), flush=True)
    doc = c.report(earlier+collected, pilot=pilot)
    save(root/('pilot.json' if pilot else 'rest.json'), collected)
    print(doc['rows_sha256'], doc['by_arm'], doc['sets'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    phase = parser.add_mutually_exclusive_group(required=True)
    phase.add_argument('--pilot', action='store_true')
    phase.add_argument('--pin')
    args = parser.parse_args()
    run(args.root.resolve(), args.pilot, args.pin)
