"""Evaluator-only kinematic observations. No policy input and no change to Core scoring."""
from __future__ import annotations

import hashlib
import json
import math
import re

import numpy as np

SCHEMA = 'vla-diag-motion-v1'


def require(value, why):
    if not value:
        raise ValueError(why)


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def track(masks, xyz, initial_z, goals, shift=None, slip=None):
    """One target, 1-based completion times. A broken bilateral streak cannot carry over."""
    h = len(masks)
    require(h == len(xyz) == len(goals) and h > 0, 'Motion trace length')
    require(all(type(m) is int and 0 <= m <= 3 for m in masks), 'Finger masks')
    require(all(t is None or type(t) is int and 1 <= t <= h for t in (shift, slip)), 'Intervention')
    streak = clear = 0
    attempts = []
    current = None
    for t, (m, pos) in enumerate(zip(masks, xyz), 1):
        if t == shift:  # pre-action relocation breaks continuity without attributing motion or release
            if current is not None:
                current['censored_by_shift'] = True
            current = None
            streak = clear = 0
        streak = streak + 1 if m == 3 else 0
        clear = clear + 1 if m == 0 else 0
        if streak == 3:
            anchor = pos[:2]
            current = dict(grasp=t, lift=None, transport=None, break_step=None, clear3=None,
                           goal_at_clear3=None, forced_overlap=False, censored_by_shift=False)
            attempts.append(current)
        if current is None:
            continue
        if slip is not None and slip < t <= slip + 15:
            current['forced_overlap'] = True
        if streak >= 3:
            if pos[2] - initial_z >= .035:
                if current['lift'] is None:
                    current['lift'] = t
                if current['transport'] is None and math.dist(anchor, pos[:2]) >= .050:
                    current['transport'] = t
        elif current['break_step'] is None:
            current['break_step'] = t
        if clear == 3:
            current.update(clear3=t, goal_at_clear3=bool(goals[t-1]))
            current = None
    return dict(touch=next((i for i, m in enumerate(masks, 1) if m), None), attempts=attempts)


def motion_trace(targets, z0, positions, contacts, goals, events):
    """Keep only events and a digest; do not export poses or per-step privileged data."""
    xyz = np.asarray(positions, dtype='<f8')
    base = np.asarray(z0, dtype='<f8')
    require(len(set(targets)) == len(targets) > 0 and base.shape == (len(targets),), 'Target identities')
    require(xyz.shape == (len(contacts), len(targets), 3) and len(contacts) == len(goals)
            and np.isfinite(xyz).all() and np.isfinite(base).all(), 'Invalid motion data')
    masks = [[frame.get(obj, 0) for frame in contacts] for obj in targets]
    flags = [bool(g) for g in goals]
    shift = events.get('c3a_trigger_step')
    slip = events.get('c3b_trigger_step')
    h = hashlib.sha256(encoded([targets, contacts, flags, shift, slip]))
    h.update(base.tobytes())
    h.update(xyz.tobytes())
    return dict(schema=SCHEMA, trace_sha256=h.hexdigest(), targets=[
        track(row, xyz[:, j], base[j], flags, shift if j == 0 else None, slip)
        for j, row in enumerate(masks)])


def receipt(spec, result):
    """Identical in the live evaluator and the separate action-only CPU replay."""
    binding = {k: spec[k] for k in ('episode_id', 'pair_group_id', 'task_uid', 'suite', 'init_index',
                                    'seed', 'probe', 'dimension', 'instruction', 'primary_targets')}
    for k in ('executed_actions_sha256', 'terminal_state_sha256', 'handover_state_sha256'):
        require(re.fullmatch('[0-9a-f]{64}', result[k]), 'Invalid motion binding')
        binding[k] = result[k]
    data = result['motion']
    require(data['schema'] == SCHEMA and len(data['targets']) == len(spec['primary_targets'])
            and re.fullmatch('[0-9a-f]{64}', data['trace_sha256']), 'Invalid motion fields')
    events = {k: v for k, v in result['probe_events'].items() if k != 'mean_occluded_area_px'}
    binding.update(motion=data, score=result['score'], events=events)
    return hashlib.sha256(encoded(binding)).hexdigest()
