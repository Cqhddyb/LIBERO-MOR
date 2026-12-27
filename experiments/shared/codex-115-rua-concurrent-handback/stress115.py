"""Stress the existing trusted RUA host with early returns under concurrent simulation."""
from __future__ import annotations

import argparse
import gzip
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-112-rua-hybrid-parity'))
import parity112 as base
from parity112 import CAMERAS, Frames, Hybrid, PLAN, encode, live, need, sha

PROTOCOL = 'atlas-four-process-handoff-v1'
PIN = 'c3a210f563e3d92db03a85f1454a7171911682377e8406bb1bdcf4151d8f0b87'
REASONS = ('cancelled', 'interrupted', 'failed', 'timeout')
WIDTH = 4


def roster():
    blob = (base.PARENT/'other_starts.json.gz').read_bytes()
    need(sha(blob) == PIN, 'wrong command source')
    rows = [r['row'] for r in json.loads(gzip.decompress(blob))['records']]
    jobs = []
    for i, r in enumerate(rows):
        case = PLAN[i+8]
        need(r['key'] == case.key and r['replay'] == sha(encode(r['physical'])) and
             case.init in (0,2,3,4) and case.init == r['init'] and case.fault is r['fault'], 'not the other starts')
        wave, lane = divmod(i, WIDTH)
        reason = REASONS[(wave+lane) % WIDTH]
        mask = CAMERAS[lane % 2]
        key = sha(encode([PROTOCOL, r['key'], r['replay'], wave, lane, reason, mask]))
        jobs.append(dict(key=key, parent=r['key'], index=i+8, wave=wave, lane=lane, reason=reason, mask=mask))
    need(len(jobs) == len({j['key'] for j in jobs}) == 32, 'not a complete panel')
    return rows, jobs


def expected_images(job, row):
    raw, public = [], []
    for tick, stage in ((140, 1), (240, 2)):
        for cam, value in zip(CAMERAS, row['online']['decisions'][stage]['rgb'], strict=True):
            need(value != base.BLACK, 'blank source')
            raw.append([tick, cam, value])
            public.extend([[tick, cam, base.BLACK if tick == 140 and job['mask'] == cam else value]]*2)
    return sha(encode(raw)), sha(encode(public))


def drive(session, tape, reason, sample, rendezvous):
    """Exercise hand-back without extra physics ticks. The controller sees no outcome data."""
    denials, blocks = [], []

    def submit(t, lease=None):
        blocks.append(session.submit(tape[t:t+20].tolist(), frame=t, lease=lease))

    def denied(t, lease, why):
        try:
            submit(t, lease)
        except ValueError as exc:
            need(str(exc) == why and session.tick == t and session.remaining == 280-t, 'non-atomic rejection')
            denials.append([t, why])
        else:
            raise ValueError('forbidden command admitted')

    for t in range(0, 120, 20):
        submit(t)
    wrong, over = 'wrong owner or stale action', 'block exceeds budget'
    with session.delegate(60, frame=120) as token:
        submit(120, token)
        sync = rendezvous()
        denied(140, None, wrong)
        sample(140)
        session.release(token, reason)
    need(session.owner == 'direct', 'no early hand-back')
    denied(140, token, wrong)
    for t in range(140, 240, 20):
        submit(t)
    sample(240)
    with session.delegate(30, frame=240) as token:
        submit(240, token)
        denied(260, token, over)
    need(session.owner == 'direct', 'no budget hand-back')
    denied(260, token, wrong)
    submit(260)
    return dict(blocks=blocks, denials=denials, events=session.events, owner=session.owner,
                steps=session.tick, remaining=session.remaining, sync=sync)


def expected_control(job):
    events = [dict(start=t, limit=limit, end=t+20, reason=reason, returned=True, can_act=True, remaining=260-t)
              for t, limit, reason in [(120,180,job['reason']), (240,270,'budget')]]
    blocks = [dict(start=t, end=t+20, remaining=260-t, writer='skill' if t in (120,240) else 'direct')
              for t in range(0,280,20)]
    denied = [[t,'block exceeds budget' if i==2 else 'wrong owner or stale action']
              for i, t in enumerate([140,140,260,260])]
    return dict(blocks=blocks, denials=denied, events=events, owner='closed', steps=280, remaining=0)


def validate(job, row, receipt):
    sync = receipt['sync']
    need(type(sync) is list and len(sync) == 3 and all(type(t) is int for t in sync) and
         0 < sync[0] < sync[1] and 0 <= sync[2] < WIDTH, 'bad worker interval')
    raw, public = expected_images(job,row)
    p = row['physical']
    expected = dict(job=job, sync=sync, **expected_control(job), requests=8, hits=4, captures=4, renders=8,
                    raw=raw, public=public, asked=p['requested'], executed=p['commands'], states=p['states'],
                    process=sha(encode(p['process'])), endpoint=sha(encode(p['endpoint'])))
    need(encode(receipt) == encode(expected), 'source, permission, transfer or physical mismatch')


def wave_check(items):
    need(len(items) == WIDTH and len({r['job']['wave'] for r in items}) == 1 and
         {r['job']['lane'] for r in items} == set(range(WIDTH)) and
         {r['sync'][2] for r in items} == set(range(WIDTH)), 'worker slot drift')
    overlap = min(r['sync'][1] for r in items) - max(r['sync'][0] for r in items)
    need(overlap > 0, 'no overlapping grant at tick 140')
    return overlap


def episode(job, tape, env, renderer, rendezvous):
    case = PLAN[job['index']]
    t = case.trial
    initial = env.env._get_observations()
    rec = live.pc.TransferRecorder(env, t.scene_id, t.goal, 280)
    asked, executed, states, codes, raw, public = [], [], [], [], [], []

    def step(cmd):
        tick = len(asked)+1
        need(cmd.tobytes() == tape[tick-1].tobytes(), 'changed order, duplicate or extra command')
        asked.append(cmd.copy())
        if tick == 221:
            step.stuck = bool(case.fault and asked[-2][-1] == 1 and cmd[-1] == -1)
        u = live.actuate(cmd, tick, step.stuck)
        executed.append(u.copy())
        obs, _, _, _ = env.env.step(u.copy())
        live.pc.check_sim_healthy(env)
        states.append(sha(np.asarray(env.get_sim_state(), dtype='<f8').tobytes()))
        rec.tick(u[-1])
        if tick > 270:
            codes.append(live.pc.atom_codes(env, rec, t.scene))
        return obs
    step.stuck = False

    def capture(camera):
        rgb = live.sensor.observe(env, camera, renderer)['color']
        raw.append([len(states),camera,sha(rgb.tobytes())])
        return rgb

    def transform(tick, camera, profile, rgb):
        need(profile == 'public', 'unknown view permission')
        return np.zeros_like(rgb) if tick == 140 and camera == job['mask'] else rgb

    frames = Frames(capture, transform, version=PROTOCOL+job['mask'], permissions={'public': CAMERAS})
    session = Hybrid(case.order, initial, step, frames=frames)

    def sample(tick):
        for camera in CAMERAS:
            for _ in range(2):
                img = session.read(camera, frame=tick, profile='public')
                public.append([tick, camera, sha(img.tobytes())])
                img.fill(37)
        need(len(states) == session.tick == tick, 'sensor tick drift')

    control = drive(session, tape, job['reason'], sample, rendezvous)
    proc = rec.finish()
    proc.pop('clock')
    return dict(job=job, **control, requests=frames.requests, hits=frames.hits, captures=frames.captures,
                renders=renderer.renders, raw=sha(encode(raw)), public=sha(encode(public)),
                asked=sha(np.array(asked,'<f4').tobytes()), executed=sha(np.array(executed,'<f4').tobytes()),
                states=sha(encode(states)), process=sha(encode(proc)),
                endpoint=sha(encode(live.pc.terminal_readout(codes, None))))


def worker(root, source, lane, begin, stop, barrier, origin):
    def rendezvous():
        entered = monotonic_ns()-origin
        ticket = barrier.wait(timeout=150)
        return [entered, monotonic_ns()-origin, ticket]
    try:
        config = root/f'worker-{lane}-{begin}'
        config.mkdir()
        need(live.configure(config) == live.prior()['stack'], 'runtime drift')
        live.sensor.software_device()
        import mujoco as mj
        rows, jobs = roster()
        for i in range(begin+lane,stop,WIDTH):
            row, job = rows[i], jobs[i]
            tape = base.archive(source,row)
            work = root/job['key']
            work.mkdir()
            live.save(work/'attempt.json', job)
            t = PLAN[job['index']].trial
            with (work/'episode.bddl').open('xb') as f:
                f.write(t.scene.compile(t.init,t.goal)[1].encode())
            env = live.pc.smoke.handover(t,work,None)
            try:
                model = env.sim.model._model
                model.vis.quality.offsamples = 0
                renderer = mj.Renderer(model,height=256,width=256)
                try:
                    result = episode(job,tape,env,base.CountedRenderer(renderer),rendezvous)
                finally:
                    renderer.close()
            finally:
                env.close()
            live.save(work/'observed.json', result)
            validate(job,row,result)
            live.save(work/'receipt.json', result)
            barrier.wait(timeout=150)
            if lane == 0:
                load(root,i+WIDTH,begin=i)
                print('VERIFIED WAVE',i//WIDTH,flush=True)
            barrier.wait(timeout=150)
    except BaseException:
        barrier.abort()
        raise


def load(root, stop, begin=0):
    rows,jobs = roster()
    result = []
    for i in range(begin,stop):
        row,job = rows[i],jobs[i]
        receipt = json.loads((root/job['key']/'receipt.json').read_bytes())
        validate(job,row,receipt)
        result.append(receipt)
        if len(result) % WIDTH == 0:
            wave_check(result[-WIDTH:])
    return result


def run(root, source, stop):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and stop in (4,32), 'CPU required')
    begin = 0 if stop == 4 else 4
    if begin:
        load(root,begin)
    else:
        root.mkdir()
    rows,jobs = roster()
    need(not any((root/j['key']).exists() for j in jobs[begin:]), 'previous attempt')
    for row in rows:
        base.archive(source,row)
    ctx = mp.get_context('spawn')
    origin, barrier = monotonic_ns(), ctx.Barrier(WIDTH)
    workers = [ctx.Process(target=worker,args=(root,source,i,begin,stop,barrier,origin)) for i in range(WIDTH)]
    for proc in workers:
        proc.start()
    for proc in workers:
        proc.join()
    need(all(p.exitcode == 0 for p in workers), 'worker failed')
    load(root,stop)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('root', type=Path)
    parser.add_argument('--stop', type=int, choices=(4,32), required=True)
    opt = parser.parse_args()
    run(opt.root.resolve(), opt.source.resolve(), opt.stop)
