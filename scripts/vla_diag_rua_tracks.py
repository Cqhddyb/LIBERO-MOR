"""Compare verified RUA evidence groups. Never grants a score or ranking.

Input is a projection made by trusted receipt validators, not a model's claims.
Each condition ID covers scene, reset, task and intervention, not the policy.
The roster commitment comes from the registered plan, before reading outcomes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re


VERSION = 'rua-comparison-v1'
FIELDS = set('version phase policy panel cells caller tools tool_pin control judge privileged '
             'start ticks hz clock max_new_tokens decision_ticks practice examples feedback cache sensor_cache '
             'time_boundary timing_match runtime'.split())
PHYSICAL = ('phase', 'panel', 'caller', 'tools', 'tool_pin', 'control', 'judge', 'privileged',
            'start', 'ticks', 'hz', 'clock', 'max_new_tokens', 'decision_ticks', 'practice', 'examples', 'feedback')
TIMING = ('cache', 'sensor_cache', 'time_boundary', 'runtime', 'timing_match')


def require(ok, why):
    if not ok:
        raise ValueError(why)


def digest(data):
    raw = json.dumps(data, allow_nan=False, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(raw).hexdigest()


def pin(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}', x) and x != '0'*64


def panel(conditions):
    ids = list(conditions)
    require(ids and all(pin(k) for k in ids) and len(set(ids)) == len(ids), 'invalid or duplicate condition')
    return digest(sorted(ids))


def validate(group):
    require(type(group) is dict and set(group) == FIELDS and group['version'] == VERSION, 'unknown profile')
    g = group
    phase = g['phase']
    require(phase in ('episode', 'suffix', 'replay'), 'unknown evidence type')
    replay = phase == 'replay'
    require(g['policy'] is None if replay else pin(g['policy']), 'policy identity')
    require(all(pin(g[k]) for k in ('tool_pin', 'judge', 'runtime')), 'unbound host profile')
    require(type(g['privileged']) is bool, 'missing evaluator isolation')
    require(g['timing_match'] is None or pin(g['timing_match']), 'unbound timing evidence')
    require(g['time_boundary'] in ('loop', 'loop_and_final_observation', 'full_including_declaration'), 'clock scope')
    require(g['clock'] in ('lockstep', 'continuous') and g['sensor_cache'] in ('frame', 'none'), 'unknown clock or cache')
    require(g['control'] in ('pose_skills', 'direct_osc', 'delegated_osc'), 'unknown authority')
    for field in ('caller', 'tools'):
        modalities = g[field]
        allowed = {'language', 'front_rgb', 'wrist_rgb', 'opening', 'history', 'proprio', 'depth',
                   'frozen_rgbd_estimates', 'continuous_commands', 'none'}
        require(type(modalities) is list and modalities and all(type(x) is str and x in allowed for x in modalities)
                and modalities == sorted(set(modalities)) and ('none' not in modalities or len(modalities) == 1),
                'explicit unique sorted permissions required')
    require(all(type(g[k]) is int for k in ('ticks', 'hz', 'start', 'examples')) and g['ticks'] > 0 and g['hz'] > 0,
            'invalid budget')
    require((0 < g['start'] < g['ticks']) if phase == 'suffix' else g['start'] == 0, 'execution window')
    require(type(g['max_new_tokens']) is int and (g['max_new_tokens'] == 0 if replay else g['max_new_tokens'] > 0),
            'missing generation limit')
    decisions = g['decision_ticks']
    require(type(decisions) is list and all(type(t) is int and g['start'] <= t <= g['ticks'] for t in decisions)
            and decisions == sorted(set(decisions)) and
            ((not decisions) if replay else (decisions and decisions[0] == g['start'])), 'decision schedule')
    require(g['cache'] in ('fresh', 'identical_request', 'no_inference') and
            (g['cache'] == 'no_inference') == replay, 'inference provenance')
    if g['examples'] == 0:
        require(g['practice'] is None and g['feedback'] == 'none', 'inconsistent practice')
    else:
        require(not replay and g['examples'] > 0 and pin(g['practice']) and
                g['feedback'] in ('masked','shown'), 'missing practice evidence')
    cells = g['cells']
    require(type(cells) is list and all(type(c) is dict and set(c) == {'id','key','basis','fresh','reused'}
                                         for c in cells), 'wrong receipt schema')
    require(panel(c['id'] for c in cells) == g['panel'], 'mismatched roster')
    require(all(pin(c['key']) for c in cells) and len({c['key'] for c in cells}) == len(cells), 'reused evidence')
    for c in cells:
        require(c['basis'] is None if phase == 'episode' else pin(c['basis']), 'missing prefix or tape')
        n, m = c['fresh'], c['reused']
        require(type(n) is int and type(m) is int and min(n, m) >= 0 and n+m == len(decisions) and
                (m == 0 or g['cache'] == 'identical_request'), 'decision ledger mismatch')
    return {c['id']: c for c in cells}


def compare(left, right):
    """Describe comparability, not causal identification. No implicit intersection scoring."""
    a, b = validate(left), validate(right)
    shared = a.keys() & b.keys()
    reasons = [k for k in PHYSICAL if left[k] != right[k]]
    if left['privileged'] or right['privileged']:
        reasons.append('privileged_input')
    if {c['key'] for c in a.values()} & {c['key'] for c in b.values()}:
        reasons.append('overlapping_evidence')
    if any(a[k]['basis'] != b[k]['basis'] for k in shared):
        reasons.append('basis')
    time_reasons = [k for k in TIMING if left[k] != right[k]]
    if left['timing_match'] is None or right['timing_match'] is None:
        time_reasons.append('no_matched_timing_protocol')
    if any(g['cache'] != 'fresh' for g in (left, right)):
        time_reasons.append('not_all_fresh')
    # Under a running clock, optimisations and hardware can change the physical result itself.
    if 'continuous' in (left['clock'], right['clock']):
        reasons.extend('pace_'+v for v in time_reasons)
    scope = 'separate'
    if not reasons and left['phase'] == 'episode':
        scope = 'descriptive_episode'
    elif left['phase'] == right['phase'] == 'suffix':
        if not reasons:
            scope = 'matched_suffix'
        elif reasons == ['feedback'] and left['policy'] == right['policy'] and not set(time_reasons) - {'no_matched_timing_protocol'}:
            scope = 'feedback_only_suffix'
    elif left['phase'] == right['phase'] == 'replay' and set(reasons) <= {'control'}:
        if left['runtime'] == right['runtime'] and left['time_boundary'] == right['time_boundary']:
            scope = 'runtime_control_only'
    return dict(scope=scope, left=len(a), right=len(b), common=len(shared),
                physical_differences=reasons, timing_exclusions=time_reasons,
                compare_policy_latency=scope == 'descriptive_episode' and not time_reasons,
                ranking_authorized=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('file', type=Path, help='mapping from system names to verified profiles')
    p.add_argument('left')
    p.add_argument('right')
    a = p.parse_args()
    groups = json.loads(a.file.read_bytes())
    print(json.dumps(compare(groups[a.left], groups[a.right]), indent=2))


if __name__ == '__main__':
    main()
