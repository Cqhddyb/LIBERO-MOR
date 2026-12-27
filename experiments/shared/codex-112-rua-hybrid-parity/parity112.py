"""Fixed-command 2x2 physical parity. No model, task selection, or new success scores."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import gzip
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
PARENT = HERE.parent/'codex-100-rua-atlas-8b-live'
sys.path.insert(0, str(PARENT))
from physical_peer import PLAN, encode, live, need, sha
from vla_diag_rua_hybrid import Frames, Hybrid, PROFILE

PROTOCOL = 'atlas-matched-ownership-read-v1'
PIN = '274fc1d6e44134c0e1d2224d66021ec8f592d5fb3ce69892d1f067baca04da6b'
ARMS = ('direct_repeat', 'hybrid_repeat', 'hybrid_cache', 'direct_cache')
CAMERAS = live.sensor.CAMERAS
TICKS = live.TICKS
MASK = 'external-black-at-140-v1'
BLACK = sha(bytes(256*256*3))
GRANTS = ((20, 140), (140, 240), (240, 260))
READERS = ('policy', 'skill', 'vision')
N = 280


def parents():
    blob = (PARENT/'development.json.gz').read_bytes()
    need(sha(blob) == PIN, 'changed parent archive')
    doc = json.loads(gzip.decompress(blob))
    result = [r['row'] for r in doc['records']]
    need(len(result) == 8 and doc['part'] == 'development', 'wrong parent panel')
    for case, r in zip(PLAN[:8], result, strict=True):
        need(case.init == r['init'] == 1 and case.key == r['key'] and case.fault is r['fault'] and
             r['replay'] == sha(encode(r['physical'])), 'wrong source or replay')
    return result


def schedule(rows):
    result = []
    for i, r in enumerate(rows):
        for k in range(4):
            arm = ARMS[(i+k) % 4]
            key = sha(encode([PROTOCOL, PROFILE, MASK, r['key'], r['replay'], arm, GRANTS, TICKS, READERS, N]))
            result.append(dict(key=key, parent=r['key'], arm=arm, index=i))
    need(len({x['key'] for x in result}) == 32, 'not all arms are distinct')
    need(sha(encode(result)) == 'ebbe3838bf3492e7172e187a45b7f0b795f31f4bde6903520e59c7b2e2047601', 'roster drift')
    return result


def archive(source, row):
    block = np.load(source/row['key']/'requested.npy', allow_pickle=False)
    need(block.dtype == np.dtype('<f4') and block.shape == (N, 7) and np.isfinite(block).all() and
         np.max(np.abs(block)) <= 1 and sha(block.tobytes()) == row['physical']['requested'], 'changed command tape')
    return block


def publish(tick, camera, profile, rgb):
    need(profile == 'public', 'unregistered audience')
    if tick == 140 and camera == CAMERAS[0]:
        rgb.fill(0)
    return rgb


def expected_reads(row, cached):
    reads, source = [], []
    for k, tick in enumerate(TICKS):
        for reader in READERS:
            for camera, raw in zip(CAMERAS, row['online']['decisions'][k]['rgb'], strict=True):
                masked = tick == 140 and camera == CAMERAS[0]
                need(raw != BLACK, 'black source is not a useful mask control')
                reads.append([tick, reader, camera, BLACK if masked else raw])
                if not cached or reader == READERS[0]:
                    source.append([tick, camera, raw])
    return reads, source


def expected(job, row):
    hybrid = job['arm'].startswith('hybrid')
    reads, source = expected_reads(row, job['arm'].endswith('cache'))
    grants = [dict(start=t, end=end, limit=end, remaining=N-end, reason='completed', returned=True, can_act=True)
              for t, end in GRANTS] if hybrid else []
    commands = [dict(start=t, end=t+20, remaining=N-t-20,
                     writer='skill' if hybrid and 20 <= t < 260 else 'direct') for t in range(0, N, 20)]
    p = row['physical']
    return dict(job=job, grants=grants, commands=commands, requests=len(reads), hits=len(reads)-len(source),
                captures=len(source), renders=2*len(source), raw=sha(encode(source)), public=sha(encode(reads)),
                steps=N, remaining=0, owner='closed', asked=p['requested'], executed=p['commands'],
                states=p['states'], process=sha(encode(p['process'])), endpoint=sha(encode(p['endpoint'])),
                changed=p['changed'])


def validate(job, row, receipt):
    timing = receipt['timing_ns']
    need(set(timing) == {'wall', 'read', 'tail'} and all(type(n) is int and n > 0 for n in timing.values()) and
         timing['tail'] <= timing['read'] < timing['wall'], 'timing drift')
    need(encode(receipt) == encode(dict(expected(job, row), timing_ns=timing)), 'physical, view or authority mismatch')


class CountedRenderer:
    """Count actual RGB and depth render() calls, not just observation requests."""
    def __init__(self, renderer):
        self.inner = renderer
        self.renders = 0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def render(self):
        self.renders += 1
        return self.inner.render()


def episode(env, renderer, job, tape):
    pc = live.pc
    case = PLAN[job['index']]
    trial = case.trial
    obs = env.env._get_observations()
    rec = pc.TransferRecorder(env, trial.scene_id, trial.goal, N)
    asked, executed, states, codes = [], [], [], []
    raw, reads, commands = [], [], []

    def step(command):
        tick = len(asked)+1
        need(command.dtype == np.float32 and command.tobytes() == tape[tick-1].tobytes(), 'action drift')
        asked.append(command.copy())
        if tick == 221:
            step.interrupt = bool(case.fault and asked[-2][-1] == 1 and command[-1] == -1)
        actual = live.actuate(command, tick, step.interrupt)
        executed.append(actual.copy())
        current, _, _, _ = env.env.step(actual.copy())
        pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(), dtype='<f8').tobytes()))
        rec.tick(actual[-1])
        if tick > N-10:
            codes.append(pc.atom_codes(env, rec, trial.scene))
        return current
    step.interrupt = False

    def capture(camera):
        image = live.sensor.observe(env, camera, renderer)['color']
        raw.append([len(states), camera, sha(image.tobytes())])
        return image

    frames = Frames(capture, publish, permissions={'public': CAMERAS}, version=MASK,
                    cache=job['arm'].endswith('cache'))
    session = Hybrid(case.order, obs, step, budget=N, frames=frames)

    def sample(tick):
        for reader in READERS:
            for camera in CAMERAS:
                frame = session.read(camera, frame=tick, profile='public')
                reads.append([tick, reader, camera, sha(frame.tobytes())])
                frame.fill(19)  # mutating a returned copy must not affect any subsequent consumer
        need(len(states) == session.tick == tick and session.remaining == N-tick, 'read changed time')

    start = perf_counter_ns()
    sample(0)
    for lo, hi in ((0, 20), *GRANTS, (260, N)):
        grant = job['arm'].startswith('hybrid') and (lo, hi) in GRANTS
        with session.delegate(hi-lo, frame=lo) if grant else nullcontext() as lease:
            for t in range(lo, hi, 20):
                commands.append(session.submit(tape[t:t+20].tolist(), frame=t, lease=lease))
        need(session.owner == ('closed' if hi == N else 'direct'), 'missing hand-back')
        if hi in TICKS:
            if hi == N:
                prior = frames.wait_ns
            sample(hi)
    timing = dict(wall=perf_counter_ns()-start, read=frames.wait_ns, tail=frames.wait_ns-prior)
    proc = rec.finish()
    proc.pop('clock')
    a, b = np.asarray(asked, '<f4'), np.asarray(executed, '<f4')
    return dict(job=job, grants=session.events, commands=commands, requests=frames.requests,
                hits=frames.hits, captures=frames.captures, renders=renderer.renders,
                raw=sha(encode(raw)), public=sha(encode(reads)), steps=session.tick, remaining=session.remaining,
                owner=session.owner, asked=sha(a.tobytes()), executed=sha(b.tobytes()), states=sha(encode(states)),
                changed=(np.flatnonzero(np.any(a != b, axis=1))+1).tolist(), process=sha(encode(proc)),
                endpoint=sha(encode(pc.terminal_readout(codes, None))), timing_ns=timing)


def run(source, root, stop):
    rows = parents()
    jobs = schedule(rows)
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and stop in (4, 32), 'CPU only or unknown split')
    tapes = [archive(source, r) for r in rows]
    start = 0 if stop == 4 else 4
    if not start:
        root.mkdir()
    for job in jobs[:start]:
        saved = json.loads((root/job['key']/'receipt.json').read_bytes())
        validate(job, rows[job['index']], saved)
    need(all(not (root/j['key']).exists() for j in jobs[start:]), 'an attempt already exists')
    part = root/str(stop)
    part.mkdir()
    need(live.configure(part) == live.prior()['stack'], 'simulator version')
    live.sensor.software_device()
    import mujoco as mj
    for index in range(start, stop):
        job = jobs[index]
        i = job['index']
        trial = PLAN[i].trial
        work = root/job['key']
        work.mkdir()
        live.save(work/'attempt.json', job)
        with (work/'episode.bddl').open('xb') as f:
            f.write(trial.scene.compile(trial.init, trial.goal)[1].encode())
        env = live.pc.smoke.handover(trial, work, None)
        try:
            model = env.sim.model._model
            model.vis.quality.offsamples = 0
            renderer = mj.Renderer(model, height=256, width=256)
            try:
                receipt = episode(env, CountedRenderer(renderer), job, tapes[i])
            finally:
                renderer.close()
        finally:
            env.close()
        live.save(work/'observed.json', receipt)
        validate(job, rows[i], receipt)
        live.save(work/'receipt.json', receipt)
        print('VERIFIED', index, job['arm'], flush=True)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path, help='private 100 development run directory')
    ap.add_argument('root', type=Path)
    ap.add_argument('--stop', type=int, required=True, choices=(4, 32))
    opts = ap.parse_args()
    run(opts.source.resolve(), opts.root.resolve(), opts.stop)
