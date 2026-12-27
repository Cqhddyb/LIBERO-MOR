"""Verify Codex-096 archive, full control clocks and pairs independently of success."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re

import numpy as np

from fixed_plan import (CHECKPOINT, CONDITIONS, EXPERIMENT, FROZEN, HERE, OPENPI, SUITES,
                        digest, load, require, text_hash)
from fixed_rollout import CAMERAS, LIBERO, encode
from archive_fixed import ARCHIVE
from replay_fixed import parse_bddl_semantics, replay

EVIDENCE = HERE / 'evidence'
INDEX = '55aeacf06821b63e3531b2b064501c9732aa0f5afe9a1c2bf3d5a2b607447e20'
CHECKER = '9e7fd895b8aa35b8c8b898a328f20ca54957c11885c3f7ff73852ecc20d73583'
RUNNERS = {'0a8153b2236c59d06b5a517f4f266c53413466dd7704658be121ab3cc7c939b1',  # 5f04740
           'fcd6334d69c085cec0575cbcda7429ed80dc6e4311d7fe34393c9a97b130bc07'}  # 80c8188


def is_hash(x):
    return isinstance(x, str) and bool(re.fullmatch('[a-f0-9]{64}', x))


def read_index(root, plan):
    require(text_hash(root/'index.json') == INDEX, 'evidence inventory drift')
    index = json.loads((root/'index.json').read_bytes())
    expected = {f'{part}/{r["suite"]}/{r["id"]}.json.gz' for r in plan['rows']
                if r['status'] == 'planned' for part in ('traces', 'replay')}
    present = {f.relative_to(root).as_posix() for f in root.rglob('*') if f.is_file()}
    require(index['archive_sha256'] == ARCHIVE and set(index['sha256']) == expected and
            present == expected | {'index.json'}, 'missing, duplicate or unplanned evidence')
    require(text_hash(HERE/'replay_fixed.py') == CHECKER and text_hash(HERE/'fixed_rollout.py') in RUNNERS,
            'checker or runner drift')
    runtimes = index['runtime_by_original_digest']
    for key, runtime in runtimes.items():
        backend = runtime['backend']
        require(is_hash(key) and runtime['experiment'] == EXPERIMENT and runtime['runner_sha256'] in RUNNERS
                and runtime['plan_sha256'] == digest(plan) and runtime['suite'] in SUITES
                and runtime['checkpoint_digest'] == CHECKPOINT and runtime['openpi_revision'] == OPENPI
                and runtime['device'] == 'NVIDIA H20' and backend['config_name'] == 'pi05_libero'
                and backend['uses_proprio'] is False and backend['is_pytorch'] is False
                and backend['replan_horizon'] == 5, 'runtime mismatch')
    require(len({digest([r['backend'], r['openpi_code'], r['jax']]) for r in runtimes.values()}) == 1,
            'inconsistent backend')
    return index


def read_file(root, index, name):
    raw = (root/name).read_bytes()
    require(sha256(raw).hexdigest() == index['sha256'][name], 'changed evidence ' + name)
    plain = gzip.decompress(raw)
    data = json.loads(plain)
    require(plain == encode(data), 'noncanonical evidence ' + name)
    return data


def verify_frames(frames, horizon):
    require(len(frames) == horizon, 'incomplete horizon')
    prev = 0
    for tick, frame in enumerate(frames):
        require(frame['step'] == tick and frame['query'] is (tick % 5 == 0), 'step/query drift')
        action = np.asarray(frame['action'])
        require(action.shape == (7,) and np.isfinite(action).all() and abs(action).max() <= 1.00001,
                'invalid action')
        wall, wait = frame['wall_ns'], frame['wait_ns']
        require(type(wall) is int and type(wait) is int and 0 < wait <= wall - prev and
                abs(frame['sim_s'] - (tick+1)/20) < 1e-6, 'clock drift')
        require(is_hash(frame['state_sha256']), 'bad state fingerprint')
        prev = wall
    require(set(frames[0]['images']) == set(CAMERAS) and all(is_hash(x) for x in frames[0]['images'].values()),
            'missing observation hash')


def verify_trial(row, entry, trace, receipt, runtime, plan_sha):
    h = row['horizon']
    require(trace['row'] == row and trace['plan_sha256'] == plan_sha and runtime['suite'] == row['suite'],
            'wrong trial')
    require(trace['rng_before'] == [0, row['policy_seed']] and trace['rng_after'] != trace['rng_before'],
            'JAX seed mismatch')
    expected = {k: k == entry['implementation_level'] and row['condition'] != 'clean'
                for k in ('actuator', 'scene', 'sensor', 'task', 'state')}
    require(trace['application'] == expected, 'intervention hook mismatch')
    path = LIBERO/'bddl_files'/entry['bddl_file']
    require(trace['original_instruction'] == entry['language_instruction'] and text_hash(path) == trace['bddl_sha256']
            and sha256((LIBERO/'init_files'/entry['init_states_file']).read_bytes()).hexdigest() == trace['init_sha256'],
            'asset mismatch')
    frames = trace['frames']
    verify_frames(frames, h)
    require(receipt['id'] == row['id'] and receipt['steps'] == h and receipt['renderer'] is False
            and receipt['cuda_visible'] == '' and receipt['checker_sha256'] == CHECKER
            and receipt['source_manifest_sha256'] == FROZEN and receipt['trace_sha256'] == digest(trace),
            'misbound replay receipt')
    require(receipt['states_sha256'] == digest([f['state_sha256'] for f in frames])
            and receipt['first_state_sha256'] == trace['initial_state_sha256']
            and receipt['terminal_state_sha256'] == frames[-1]['state_sha256'], 'state sequence mismatch')
    spec = parse_bddl_semantics(path)
    require(spec['goal_predicates'] == receipt['predicates'] and spec['primary_targets'] == receipt['targets']
            and len(receipt['goals']) == h and set(receipt['goals']) <= {'0', '1'}, 'goal mismatch')
    require(all(k == str(int(k)) and 1 <= int(k) <= h for k in receipt['contacts']), 'bad contact index')
    poses = receipt['target_xyz']
    peaks = np.asarray(list(receipt['peak_motion'].values()))
    require(peaks.ndim == 2 and peaks.shape[1] == 2 and np.isfinite(peaks).all() and (peaks >= 0).all()
            and set(poses) == set(receipt['targets']) & set(receipt['peak_motion']), 'bad pose inventory')
    require(all(np.shape(x) == (h+1, 3) and np.isfinite(x).all() for x in poses.values()), 'bad pose track')


def pair_reasons(group):
    """Reject on input evidence, never on outcomes. One clean reference per source state."""
    require(set(group) == set(CONDITIONS) - {'proprio_dropout_zero'}, 'partial group')
    clean = group['clean']
    cf = clean['frames'][0]
    reasons = {name: [] for name in group}
    if any(t['runtime_sha256'] != clean['runtime_sha256'] for t in group.values()):
        # Both cameras changed on a cross-worker restart despite equal MuJoCo state.
        # Even for blur/dynamics the background cannot be independently matched.
        for notes in reasons.values():
            notes.append('split_runtime_block')
    for condition, trace in group.items():
        frame = trace['frames'][0]
        require(all(trace[k] == clean[k] for k in ('bddl_sha256', 'init_sha256', 'rng_before', 'rng_after',
                                                    'original_instruction')), 'input/seed mismatch')
        if condition != 'object_dynamics':
            require(trace['initial_state_sha256'] == clean['initial_state_sha256'] and
                    frame['proprio'] == cf['proprio'], 'different settled initial state')
            if condition != 'motion_blur' and frame['images'] != cf['images']:
                reasons[condition].append('initial_rgb_mismatch')
        elif trace['initial_state_sha256'] == clean['initial_state_sha256']:
            reasons[condition].append('dynamics_not_confirmed_at_settle')
        if condition == 'motion_blur' and frame['images'] == cf['images']:
            reasons[condition].append('no_visual_change')
        if condition in ('paraphrase', 'ambiguous_instruction'):
            if trace['language'].strip().casefold() == clean['language'].strip().casefold():
                reasons[condition].append('language_no_op')
        else:
            require(trace['language'] == clean['language'] == clean['original_instruction'].lower(), 'unexpected prompt')
        if condition in ('action_delay', 'action_execution_noise'):
            if frame['action'] != cf['action']:
                reasons[condition].append('unmatched_first_command')
            if frame['state_sha256'] == cf['state_sha256']:
                reasons[condition].append('no_first_step_actuator_effect')
    return reasons


def audit(root=EVIDENCE, *, physical=False):
    if physical:
        require(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('MUJOCO_GL') == 'disable',
                'fresh CPU replay requires CUDA hidden and no renderer')
    plan, entries = load()
    index = read_index(root, plan)
    groups, evidence, invalid = defaultdict(dict), {}, {}
    for row in plan['rows']:
        if row['status'] == 'NC':
            continue
        name = row['suite'] + '/' + row['id'] + '.json.gz'
        trace = read_file(root, index, 'traces/' + name)
        receipt = read_file(root, index, 'replay/' + name)
        runtime = index['runtime_by_original_digest'][trace['runtime_sha256']]
        entry = entries[row['variant_id']]
        verify_trial(row, entry, trace, receipt, runtime, digest(plan))
        if physical:
            result = replay(trace, entry)
            result.update(id=row['id'], trace_sha256=digest(trace), checker_sha256=CHECKER)
            require(digest(result) == digest(receipt), 'new physical replay differs ' + row['id'])
        require(row['condition'] not in groups[row['pair']], 'duplicate condition')
        groups[row['pair']][row['condition']] = trace
        evidence[row['id']] = (trace, receipt)
    for group in groups.values():
        for cond, notes in pair_reasons(group).items():
            if notes:
                invalid[group[cond]['row']['id']] = notes
    return plan, evidence, invalid


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--physical', action='store_true', help='repeat the CPU replay, requires the simulator stack')
    plan, rows, excluded = audit(physical=parser.parse_args().physical)
    print('verified', len(rows), 'episodes,', sum(r['steps'] for _, r in rows.values()), 'controls')
    print('invalid', len(excluded), Counter(reason for notes in excluded.values() for reason in notes))
