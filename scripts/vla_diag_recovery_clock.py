"""Core v1: separate assignment, realized exposure and time to regain a stable grasp.

A clock starts at the scheduled end of the forced opening, not at the drop.
Only a full Core self-check is an input. No rollouts or changes to official scores.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vla_diag_core_overlap as overlap
from vla_diag_compare import verified
from vla_diag_stages import flag, need, when

CLEAN, SHIFT, SLIP = PROBES = ('s0', 'C3a_displacement', 'C3b_grasp_slip')
WINDOWS = (20, 60, 120)
MAIN = 60
OPEN = 15
SCHEMA = 'vla-diag-core-recovery-clock-v1'


def schedule(episodes):
    """Use the hash-checked manifest, never the subset a participant attempted."""
    overlap.index(episodes)
    idx = {(e['pair_group_id'], e['probe']): e for e in episodes}
    groups = {g for g, p in idx if p == SHIFT}
    need(groups == {g for g, p in idx if p == SLIP} and len(groups) == 40, 'physical schedule')
    same = ('task_uid', 'suite', 'suite_task_index', 'init_index', 'seed', 'instruction',
            'max_steps', 'primary_targets', 'allowed_receivers', 'goal_predicates')
    plan = {}
    for group in sorted(groups):
        triple = tuple(idx[group, p] for p in PROBES)
        x, y, z = triple
        need(all(x[k] == y[k] == z[k] for k in same), 'unmatched conditions')
        plan[group] = triple
    sizes = Counter(x['task_uid'] for x, _, _ in plan.values())
    need(len(sizes) == 8 and set(sizes.values()) == {5}, 'physical tasks')
    return plan


def shift_fields(spec, events):
    t = when(events, 'c3a_trigger_step', spec['max_steps'])
    xy = events['c3a_applied_shift']
    grasp = flag(events, 'c3a_regrasp_after_shift')
    need(flag(events, 'c3a_triggered') == (t is not None), 'shift trigger')
    if t is None:
        need(xy is None and not grasp, 'shift evidence without trigger')
    else:
        need(type(xy) is list and len(xy) == 2 and all(type(v) in (float, int) for v in xy)
             and xy in spec['c3_displacement_candidates'] and any(xy), 'unregistered displacement')
    return [t, xy, grasp]


def slip_fields(horizon, events):
    t = when(events, 'c3b_trigger_step', horizon)
    fired, drop, grip, lift = (flag(events, 'c3b_' + key) for key in
                               ('triggered', 'confirmed_drop', 'regrasp_after_drop', 'relift_after_drop'))
    delay = events['c3b_reaction_steps']
    need(fired == (t is not None) and fired >= drop >= grip >= lift, 'slip event chain')
    need(not fired or t >= 4, 'trigger before two stable lifted steps')
    need(not drop or t + 3 <= horizon, 'no time to observe a confirmed drop')
    # At least three ticks clear followed by three bilateral ticks. A signed
    # reaction can predate the end of the commanded open interval.
    need((type(delay) is int and t + 6 <= t + OPEN + delay <= horizon) if grip else delay is None,
         'invalid signed reaction or missing regrasp')
    return t, drop, grip, lift, delay


def extras(row, spec):
    score = row['score']
    allowed = set(spec['allowed_receivers']) - set(spec['primary_targets'])
    relaxed = flag(score, 'goal_maintained') and not (set(score['terminal_contact_steps']) - allowed)
    need(flag(score, 'relaxed') == relaxed, 'relaxed contact rule')
    return [relaxed, flag(score, 'other_run3')]


def project(specs, rows):
    """Return a compact organizer-only supplement to the existing 030 firsts."""
    need(len(rows) == len(specs) == 3, 'missing condition')
    for spec, row in zip(specs, rows, strict=True):
        need(all(row[k] == spec[k] for k in ('episode_id', 'probe', 'pair_group_id', 'seed', 'task_uid', 'init_index'))
             and row['score']['horizon'] == spec['max_steps'], 'wrong row')
    starts = {r['handover_state_sha256'] for r in rows}
    need(len(starts) == 1 and re.fullmatch('[0-9a-f]{64}', starts.pop()), 'different handovers')
    vector = shift_fields(specs[1], rows[1]['probe_events'])
    delay = slip_fields(specs[2]['max_steps'], rows[2]['probe_events'])[-1]
    return [True, *vector, delay, *(extras(r, e) for r, e in zip(rows, specs, strict=True))]


def recovery_at(horizon, trigger, delay, budget):
    """Called on confirmed drops only. Preserve known hits even in shorter logs."""
    full = horizon >= trigger + OPEN + budget
    hit = delay is not None and delay <= budget
    return dict(full=full, hit=hit, missed=full and not hit, censored=not full and not hit)


if __name__ == '__main__':
    from vla_diag_recovery_report import from_runs, text
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, nargs='+', type=Path,
                        help='one or more complete Core self-check directories, in participant order')
    parser.add_argument('--text', action='store_true')
    args = parser.parse_args()
    result = from_runs([verified(path) for path in args.out])
    print(text(result) if args.text else json.dumps(result, sort_keys=True, allow_nan=False, indent=2))
