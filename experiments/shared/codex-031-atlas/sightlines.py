"""AT02d: audit settling and agentview line of sight, without rendering or policy calls."""
from __future__ import annotations

import argparse
from collections import Counter
import concurrent.futures as cf
import hashlib
import json
import math
import os
from pathlib import Path
import re
import traceback

import numpy as np

from bank_audit import HERE, ROOMS, bank, encode, need, sha
from native_reset import NEUTRAL, configure, engine, save, seed, verdict
from reset_census import prior, report as census_report

PROTOCOL = 'AT02d-settling-and-sightline-v1'
CENSUS = '1d4af58a4fcbd39fd8b0ccdbea632b5d31a65231259dd887b62312a55523042b'
SIDE = 96


def roster():
    base = prior()
    raw = (HERE/'census.json').read_bytes().replace(b'\r\n', b'\n')
    need(sha(raw) == CENSUS, 'different AT02b source')
    new = json.loads(raw)['new_pairs']
    need(encode(census_report(base, new))+b'\n' == raw, 'AT02b drift')
    records = {r['start_id']: r['branches'] for r in base['rows']+new}
    jobs = []
    for s in bank.SCENES.values():
        for i in range(5):
            bs = records[s.start(i)['start_id']]
            v = verdict(bs)
            need(v['equal_trace'], 'matched source required')
            jobs.append((s.id, i, bs[0]['trace'], bs[0]['end'], v['accepted']))
    need(len(jobs) == 900 and sum(j[-1] for j in jobs) == 887, 'unexpected roster')
    return base['stack'], jobs


def motion(xy, axes, slots):
    xy, axes, slots = map(np.asarray, (xy, axes, slots))
    need(xy.shape == (31,5,2) and axes.shape == (31,5,3) and slots.shape == (5,2), 'shape')
    need(all(np.isfinite(a).all() for a in (xy, axes, slots)), 'non-finite')
    norm = np.linalg.norm(axes, axis=-1, keepdims=True)
    need(np.allclose(norm, 1, atol=1e-5, rtol=0), 'bad orientation')
    axes = axes / norm
    drift = np.linalg.norm(xy-xy[0], axis=-1).max(axis=0)
    tilt = np.degrees(np.arccos(np.clip((axes*axes[0]).sum(-1), -1., 1.))).max(axis=0)
    d = np.linalg.norm(xy[-1,:,None,:]-slots[None,:,:], axis=-1)
    own = np.diag(d).copy()
    np.fill_diagonal(d, np.inf)
    return dict(drift_mm=drift.tolist(), tilt_deg=tilt.tolist(), slot_mm=own.tolist(),
                not_nearest=np.where(own >= d.min(axis=1))[0].tolist())


def directions(fovy, matrix):
    need(0 < fovy < 180, 'invalid FOV')
    centers = (2*(np.arange(SIDE)+.5)/SIDE-1)*np.tan(np.deg2rad(fovy)/2)
    x, y = np.meshgrid(centers, -centers)
    # MuJoCo camera looks down local -Z; columns of cam_xmat are local axes.
    v = np.column_stack((x.ravel(), y.ravel(), -np.ones(SIDE**2))) @ matrix.reshape(3,3).T
    return np.ascontiguousarray(v/np.linalg.norm(v, axis=-1, keepdims=True))


def visibility(model, data, roots):
    import mujoco as mj
    c = model.camera('agentview').id
    need(not model.cam_orthographic[c] and not np.any(model.cam_sensorsize[c]), 'camera intrinsics')
    rays = directions(model.cam_fovy[c], data.cam_xmat[c])
    geom = np.empty(len(rays), dtype=np.int32)
    dist = np.empty(len(rays))
    groups = mj.MjvOption().geomgroup.copy()
    groups[0], groups[1] = 0, 1
    mj.mj_multiRay(model, data, data.cam_xpos[c], rays.ravel(), groups, 1, -1,
                   geom, dist, len(rays), 1e6)
    need(np.all((geom >= 0) == (dist >= 0)) and np.isfinite(dist).all(), 'ray intersection')
    # Parent body ids always precede children. The world and miss rays never vote.
    owner = np.full(model.nbody, -1, dtype=int)
    for b in range(1, model.nbody):
        owner[b] = roots.index(b) if b in roots else owner[model.body_parentid[b]]
    hits = owner[model.geom_bodyid[geom[geom >= 0]]]
    return np.bincount(hits[hits >= 0], minlength=len(roots)).tolist()


def observe(env, scene, i, trace, end):
    m = scene.start(i)
    e, d = env.env, env.sim.data._data
    seed(m['seed'])
    e.reset()
    ids = [int(e.obj_body_id[o+'_1']) for o in scene.objects]
    sites = [m['slots_mm'][o] for o in scene.objects]
    xy, axes = [], []
    h = hashlib.sha256()
    for t in range(31):
        if t:
            e.step(np.asarray(NEUTRAL))
            state = np.asarray(env.get_sim_state(), dtype='<f8')
            need(np.isfinite(state).all() and not d.warning.number.any(), 'bad state')
            h.update(state.tobytes())
        xy.append(1000*(d.xpos[ids,:2]-np.asarray(e.workspace_offset)[:2]))
        axes.append(d.xmat[ids,2::3].copy())
    need(h.hexdigest() == trace and sha(state.tobytes()) == end, 'AT02b mismatch')
    return dict(**motion(xy, axes, sites), hits=visibility(env.sim.model._model, d, ids))


def one(payload):
    pos, (scene, i, trace, end, _), root = payload
    scene = bank.SCENES[scene]
    sub = root/f'{pos:03d}'
    m = bank.export(scene.id, i, 'ap-br', sub)
    env = None
    row = dict(start_id=m['start_id'])
    try:
        env = engine(sub/'task.bddl', m['seed'])
        row.update(trace=trace, end=end, **observe(env, scene, i, trace, end))
    except Exception as e:
        (sub/'error.txt').write_text(traceback.format_exc(), encoding='utf8')
        row.update(exception=type(e).__name__)
    finally:
        if env is not None:
            env.close()
    save(sub/'sightline.json', row)
    return row


def flags(row, job):
    scene, i, trace, end, old = job
    need(row['start_id'] == bank.SCENES[scene].start(i)['start_id'], 'out of order')
    out = [] if old else ['prior']
    if 'exception' in row:
        need(set(row) == {'exception','start_id'} and re.fullmatch('[A-Za-z_][A-Za-z_0-9]*', row['exception']), 'exception')
        return out+['exception']
    need(set(row) == {'start_id','trace','end','hits','drift_mm','tilt_deg','slot_mm','not_nearest'}
         and row['trace'] == trace and row['end'] == end, 'unbound result')
    for k, limit in [('drift_mm',25), ('tilt_deg',20), ('slot_mm',35)]:
        a = row[k]
        need(len(a) == 5 and all(type(x) is float and math.isfinite(x) and x >= 0 for x in a), k)
        need(k != 'tilt_deg' or max(a) <= 180, 'angle')
        if max(a) > limit:
            out.append(k)
    wrong = row['not_nearest']
    need(wrong == sorted(set(wrong)) and all(type(x) is int and 0 <= x < 5 for x in wrong), 'nearest')
    if wrong:
        out.append('not_nearest')
    hits = row['hits']
    need(len(hits) == 5 and all(type(x) is int and x >= 0 for x in hits) and sum(hits) <= SIDE**2, 'hits')
    if min(hits[:4]) < 12:
        out.append('sightline')
    return out


def summary(rows, jobs):
    need(len(rows) == len(jobs) == 900, 'incomplete')
    reasons = Counter()
    rooms = {r: Counter() for r in ROOMS}
    failures = {}
    selected = {s: [] for s in bank.SCENES}
    for row, job in zip(rows, jobs, strict=True):
        why = flags(row, job)
        scene, i = job[:2]
        n = rooms[bank.SCENES[scene].arena]
        n['prior'] += int(job[-1])
        n['measured'] += int('exception' not in why)
        n['layout'] += int(not set(why)-{'prior','sightline'})
        n['sightline'] += int(not {'sightline','exception'}.intersection(why))
        n['joint'] += int(not why)
        if why:
            reasons.update(why)
            failures[row['start_id']] = why
        else:
            selected[scene].append(i)
    scenes = [bank.SCENES[k] for k, v in selected.items() if v]
    semantics = {s.detail(g)['semantic_id'] for s in scenes for g in bank.ASSIGNMENTS}
    return dict(by_arena=rooms, total=dict(sum(rooms.values(), Counter())), failures=failures,
                overlapping_reasons=reasons, screened_indices=selected, graphs=len(scenes),
                semantic_goals=len(semantics), scene_tasks=len(scenes)*6, policy_runs=0)


def report(rows, jobs):
    return dict(protocol=PROTOCOL, census_sha256=CENSUS, grid=SIDE, rows=rows, summary=summary(rows,jobs))


def run(root, workers, stack, jobs):
    root.mkdir(parents=True, exist_ok=False)
    os.environ.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    need(configure(root) == stack, 'runtime drift')
    payload = [(k, j, root) for k,j in enumerate(jobs)]
    first = one(payload[0])
    need('exception' not in first, 'see first private error; no other jobs submitted')
    print('First interface check:', first, flags(first,jobs[0]), flush=True)
    rows = [first]
    with cf.ProcessPoolExecutor(max_workers=workers) as pool:
        for r in pool.map(one, payload[1:], chunksize=1):
            rows.append(r)
            if len(rows)%30 == 0:
                print('Recorded',len(rows), flush=True)
    result = report(rows,jobs)
    save(root/'sightlines.json',result)
    print(result['summary']['total'], flush=True)
    return 2 if result['summary']['overlapping_reasons'].get('exception',0) else 0


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    a = p.add_mutually_exclusive_group(required=True)
    a.add_argument('--run', type=Path)
    a.add_argument('--verify', type=Path)
    p.add_argument('--workers', type=int, choices=range(1,5), default=4)
    args = p.parse_args()
    stack, jobs = roster()
    if args.run:
        raise SystemExit(run(args.run.resolve(), args.workers, stack, jobs))
    raw = args.verify.read_bytes().replace(b'\r\n',b'\n')
    if args.verify.resolve() == HERE/'sightlines.json':
        need(sha(raw) == '11df41c2eb6cf99d16225da8e29eeaa61a6c4bc6cbd6579fce5fabf9f63da41d', 'published receipt changed')
    rebuilt = report(json.loads(raw)['rows'],jobs)
    need(encode(rebuilt)+b'\n' == raw, 'receipt drift')
    print(sha(raw), rebuilt['summary']['total'])
