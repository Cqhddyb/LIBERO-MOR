"""Closed-loop, privileged-state feasibility witness. Never used to control an evaluated model."""
import argparse
import csv
import itertools
from pathlib import Path

import mujoco
import numpy as np
from scipy.spatial.transform import Rotation

from audit import (HERE, handover, healthy, inside, load_groups, make_env, read_source,
                   refs, state_hash, views)
from scoring import score_trace

SPLITS = dict(dev=('alphabet_soup', 'bbq_sauce', 'butter'),
              diagnostic=('chocolate_pudding', 'cream_cheese', 'ketchup', 'milk'),
              reserved=('orange_juice', 'salad_dressing', 'tomato_sauce'))
PHASES = dict(approach=36, descend=29, close=14, lift=31, carry=55, lower=22,
              release=12, retreat=21, settle=15)
HORIZON = sum(PHASES.values())


def grasp_pose(m, d, body):
    # Project the corners of the collision boxes, not the graphics mesh.
    ids = np.where((m.geom_bodyid == body) & (m.geom_group == 0))[0]
    assert len(ids) and np.all(m.geom_type[ids] == mujoco.mjtGeom.mjGEOM_BOX)
    signs = np.array(list(itertools.product((-1., 1.), repeat=3)))
    local = m.geom_size[ids, None, :] * signs
    corners = (local @ d.geom_xmat[ids].reshape(-1, 3, 3).transpose(0, 2, 1)
               + d.geom_xpos[ids, None, :]).reshape(-1, 3)
    # Site x axis is parallel to the finger motion. Choose the closest yaw in a tie.
    yaw = np.deg2rad(np.arange(-90, 90))
    axes = np.stack((-np.sin(yaw), np.cos(yaw)), axis=1)
    spans = np.ptp(corners[:, :2] @ axes.T, axis=0)
    j = np.argmin(spans + 1e-5 * abs(yaw))
    x, z = np.r_[axes[j], 0.], np.array([0., 0., -1.])
    frame = np.column_stack((x, np.cross(z, x), z))
    projected = corners @ frame
    center = frame @ ((projected.min(0) + projected.max(0)) / 2)
    center[2] = max(0.011, center[2] - 0.0036)  # grip site to pad offset
    return center, Rotation.from_matrix(frame), spans[j], yaw[j]


class Fingers:
    def __init__(self, env):
        self.m, self.d = env.sim.model._model, env.sim.data._data
        important = env.env.robots[0].gripper.important_geoms
        self.side = {self.m.geom(g).id: bit for k, bit in [('left_finger', 1), ('right_finger', 2)]
                     for g in important[k]}
        self.names = {self.m.body(n + '_main').id: n for n in env.env.objects_dict}
        self.streak = {n: 0 for n in self.names.values()}

    def observe(self):
        mask = {}
        for g1, g2 in self.d.contact.geom:
            if g2 in self.side:
                g1, g2 = g2, g1
            if g1 in self.side:
                name = self.names.get(self.m.geom_bodyid[g2])
                if name:
                    mask[name] = mask.get(name, 0) | self.side[g1]
        for name in self.streak:
            self.streak[name] = self.streak[name] + 1 if mask.get(name) == 3 else 0
        return mask, [n for n, k in self.streak.items() if k >= 3]


def rollout(env, row, ids, snapshot=None, verbose=False, *, on_step=None):
    m, d = env.sim.model._model, env.sim.data._data
    site = env.env.robots[0].eef_site_id
    target = row['target']
    a, b = row['A'], row['B']
    body = ids[int(target == b)]
    other = b if target == a else a
    bin_site = m.site('basket_1_contain_region').id
    grasp, orient, width, yaw = grasp_pose(m, d, body)
    start_z = d.xpos[body, 2]
    high = 0.264
    contacts = Fingers(env)
    first, first_t = 'none', None
    touch = held = lifted = carried = source_done = None
    still = peak = peak_streak = 0
    traces, images = [], []
    for phase, count in PHASES.items():
        goal = grasp.copy()
        if phase == 'approach':
            goal[2] += 0.135
        if phase == 'lift':
            goal[2] = high
        if phase in ('carry', 'lower', 'release', 'retreat', 'settle'):
            goal[:2] = d.site_xpos[bin_site, :2]
            goal[2] = high if phase in ('carry', 'retreat', 'settle') else 0.155
        close = phase in ('close', 'lift', 'carry', 'lower')
        for _ in range(count):
            delta = (goal - d.site_xpos[site]) / .05
            current = Rotation.from_matrix(d.site_xmat[site].reshape(3, 3))
            rot = (orient * current.inv()).as_rotvec() / .5
            action = np.r_[np.clip(delta, -.80, .80), np.clip(rot, -.6, .6), 1. if close else -1.]
            obs, _, done, _ = env.step(action)
            env.sim.forward()
            healthy(env)
            t = len(traces) + 1
            if done and source_done is None:
                source_done = t
            mask, stable = contacts.observe()
            peak_streak = max(peak_streak, contacts.streak[target])
            if target in mask and touch is None:
                touch = t
            if stable and first_t is None:
                first_t = t
                first = 'A' if stable == [a] else 'B' if stable == [b] else 'other'
            dz = d.xpos[body, 2] - start_z
            peak = max(peak, dz)
            if target in stable:
                held = held or t
                if dz >= .050:
                    lifted = lifted or t
                    if np.linalg.norm(d.xpos[body, :2] - d.site_xpos[bin_site, :2]) <= .050:
                        carried = carried or t
            now = inside(env, target), inside(env, other)
            traces.append(now)
            still = still + 1 if now[0] and not mask and phase in ('release', 'retreat', 'settle') else 0
            if on_step is not None and on_step(t, obs, action, mask, stable, now, contacts):
                return None  # Caller takes over this live environment at the requested step.
        if snapshot:
            _, cams = views(env)
            images.append(np.vstack(list(cams.values())))
        if verbose:
            print(phase, 'goal', goal.round(3), 'ee', d.site_xpos[site].round(3),
                  'obj', d.xpos[body].round(3), 'contact', mask, 'In', now, flush=True)
    if snapshot:
        from PIL import Image
        Image.fromarray(np.hstack(images)).save(snapshot)
    trace = score_trace(traces, HORIZON)
    assert trace['complete']
    status = ('no_grasp' if not held else 'no_lift' if not lifted else 'lost_or_short' if not carried
              else 'unstable_or_out' if still < 10 else 'pass')
    return dict(width_mm=round(1000*width, 3), yaw_deg=round(np.rad2deg(yaw)),
                first_grasp=first, first_t=first_t, touch=touch, held=held, lifted=lifted, carried=carried,
                max_streak=peak_streak, peak_mm=round(1000*peak, 3), first_in=trace['t_new'],
                first_other_in=trace['t_old'], source_done=source_done, ever=trace['window_ever'],
                final=trace['window_final'], settled_frames=still, status=status)


def run(task_id, pilot, output):
    reference = refs()
    with (HERE / 'handover.csv').open(encoding='utf-8') as f:
        linux = {(r['task'], int(r['index']), r['layout']): r['handover_hash'] for r in csv.DictReader(f)}
    groups = load_groups()
    task = sorted({t for t, i in groups})[task_id]
    first = groups[task, 0]['original_A']
    split, = (k for k, names in SPLITS.items() if first['A'][:-2] in names)
    assert not pilot or split == 'dev'
    states, _ = read_source(task, first)
    output.mkdir(parents=True, exist_ok=True)
    env = make_env(task)
    try:
        with (output / f'{task_id}.csv').open('w', encoding='utf-8', newline='') as f:
            writer = None
            for i in range(1 if pilot else 10):
                for cell, row in groups[task, i].items():
                    key = task, i, cell.split('_')[0]
                    ref = reference[key]
                    ids = handover(env, ref, row, states[i])
                    assert state_hash(env.get_sim_state()) == linux[key], (key, cell)
                    snapshot = output / 'frames.png' if pilot and task_id == 0 and cell == 'original_A' else None
                    metrics = rollout(env, row, ids, snapshot, pilot)
                    out = dict(source_task=task, init_index=i, cell=cell, split=split, target=row['target'],
                               handover_hash=linux[key], **metrics)
                    if not writer:
                        writer = csv.DictWriter(f, fieldnames=list(out), lineterminator='\n')
                        writer.writeheader()
                    writer.writerow(out)
                    f.flush()
                    print(task_id, i, cell, row['target'], metrics['status'], flush=True)
    finally:
        env.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('task_id', type=int, choices=range(10))
    p.add_argument('output', type=Path)
    p.add_argument('--pilot', action='store_true')
    args = p.parse_args()
    run(args.task_id, args.pilot, args.output)
