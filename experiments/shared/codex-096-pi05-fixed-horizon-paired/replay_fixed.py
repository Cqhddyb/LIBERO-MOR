"""Independent CPU/no-render physics replay. Save observations, never use the GPU success bit."""
from __future__ import annotations

import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path

import numpy as np

from fixed_plan import (CHECKPOINT, FROZEN, HERE, OPENPI, SUITES, digest, load, require, text_hash)
from fixed_rollout import LIBERO, encode, settle, state_hash
from language_independent_checker import require_full_horizon
from pi05_independent_checker import parse_bddl_semantics
from auditable_verifier import FourSuiteFingerMonitor, eval_predicate_conjunction


def read_trace(folder, row, plan_hash):
    runtime = {digest(item):item for item in (json.loads(p.read_bytes()) for p in folder.glob('runtime*.json'))}
    raw = gzip.decompress((folder / (row['id'] + '.json.gz')).read_bytes())
    trace = json.loads(raw)
    rt = runtime[trace['runtime_sha256']]
    require(rt['checkpoint_digest'] == CHECKPOINT and rt['openpi_revision'] == OPENPI and
            rt['suite'] == row['suite'] and rt['backend']['uses_proprio'] is False and
            rt['backend']['replan_horizon'] == 5, 'runtime/checkpoint mismatch')
    require(trace['row'] == row and trace['plan_sha256'] == rt['plan_sha256'] == plan_hash,
            'trace does not belong to this trial')
    require_full_horizon(len(trace['frames']), row['horizon'])
    for i, frame in enumerate(trace['frames']):
        require(frame['step'] == i and frame['query'] is (i % 5 == 0), 'broken trace/queue')
        action = np.asarray(frame['action'], dtype=np.float32)
        require(action.shape == (7,) and np.isfinite(action).all() and abs(action).max() <= 1.00001,
                'invalid recorded action')
    return trace, sha256(raw).hexdigest()


def poses(env):
    model = env.sim.model._model
    names = sorted(env.env.objects_dict)
    # Never silently omit an unresolved body, or treat an absent measurement as zero.
    ids = [model.body(env.env.objects_dict[n].root_body).id for n in names]
    require(len(set(ids)) == len(names), 'object mapping is not one-to-one')
    def snapshot():
        data = env.sim.data._data
        return np.asarray(data.xpos[ids]).copy().reshape(-1,3), np.asarray(data.xquat[ids]).copy().reshape(-1,4)
    return names, snapshot


def motion(positions, quats):
    require(np.isfinite(positions).all() and np.isfinite(quats).all(), 'bad object pose')
    length = np.linalg.norm(quats, axis=-1, keepdims=True)
    require((length > 0).all(), 'bad rotation')
    norm = quats / length
    cos = np.clip(np.abs(np.sum(norm * norm[0], axis=-1)), 0, 1)
    return np.linalg.norm(positions - positions[0], axis=-1).max(axis=0), np.degrees(2*np.arccos(cos)).max(axis=0)


def goal_receivers(problem, bodies, predicates):
    # Arena surfaces (main_table) are fixtures in BDDL but not instantiated
    # objects. Resolve region owners explicitly, not by guessing name prefixes.
    declared = set(bodies).union(*problem['fixtures'].values())
    result = set()
    for pred in predicates:
        if pred[0] in ('on', 'in'):
            arg = pred[2]
            receiver = problem['regions'][arg]['target'] if arg in problem['regions'] else arg
            require(receiver in declared, 'unmapped receiver ' + arg)
            result.add(receiver)
    return sorted(result)


def replay(trace, entry):
    from replay_cpu import _make_replay_env
    row = trace['row']
    require(row['task_id'] in (0,1,2) and row['suite'] in SUITES and row['status'] == 'planned', 'outside pilot')
    path = LIBERO / 'bddl_files' / entry['bddl_file']
    require(trace['bddl_sha256'] == text_hash(path) and trace['init_sha256'] ==
            sha256((LIBERO / 'init_files' / entry['init_states_file']).read_bytes()).hexdigest(), 'asset drift')
    spec = parse_bddl_semantics(path)
    active = row['condition'] != 'clean'
    env = _make_replay_env(entry=entry, condition='perturbed' if active else 'clean',
                           schedule_entries=[entry] if active else [], libero_root=LIBERO, run_seed=2026)
    try:
        settle(env, entry, row)
        require(state_hash(env) == trace['initial_state_sha256'], 'initial parity failure')
        require(str(env.language_instruction) == trace['language'], 'prompt drift')
        names, snapshot = poses(env)
        all_bodies = set(names) | set(env.env.fixtures_dict)
        targets = spec['primary_targets']
        require(set(targets) <= all_bodies, 'unknown primary target')
        receivers = goal_receivers(env.env.parsed_problem, all_bodies, spec['goal_predicates'])
        monitor = FourSuiteFingerMonitor(env, ordered_candidates=targets)
        goal, mask, hashes, states = [], {}, [], [snapshot()]
        sim_start = float(env.sim.data._data.time)
        for i, frame in enumerate(trace['frames'], 1):
            env.step(np.asarray(frame['action'], dtype=np.float32))
            fingerprint = state_hash(env)
            require(fingerprint == frame['state_sha256'], f'physics mismatch at {row["id"]}:{i}')
            require(abs(float(env.sim.data._data.time) - sim_start - frame['sim_s']) < 1e-6, 'clock mismatch')
            hashes.append(fingerprint)
            goal.append(eval_predicate_conjunction(env, spec['goal_predicates']))
            contact, _ = monitor.observe(i)
            if contact:
                mask[str(i)] = contact
            states.append(snapshot())
        pos, quat = (np.stack(series) for series in zip(*states))
        translation, rotation = motion(pos, quat)
        return dict(steps=len(hashes), states_sha256=digest(hashes), first_state_sha256=trace['initial_state_sha256'],
                    terminal_state_sha256=hashes[-1], targets=targets, receivers=receivers,
                    predicates=spec['goal_predicates'], goals=''.join('1' if v else '0' for v in goal),
                    contacts=mask, target_xyz={n:pos[:,i].tolist() for i,n in enumerate(names) if n in targets},
                    peak_motion={n:[float(translation[i]),float(rotation[i])] for i,n in enumerate(names)},
                    cuda_visible='', renderer=False, source_manifest_sha256=FROZEN)
    finally:
        env.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--suite', choices=SUITES, required=True)
    parser.add_argument('--available-only', action='store_true')
    args = parser.parse_args()
    require(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.environ.get('MUJOCO_GL') == 'disable',
            'must run in a CPU-only, no-render process')
    doc, entries = load()
    root = args.out / args.suite
    root.mkdir(parents=True, exist_ok=True)
    folder = args.run / args.suite
    count = 0
    for row in doc['rows']:
        if row['suite'] != args.suite or row['status'] != 'planned':
            continue
        name = row['id'] + '.json.gz'
        if args.available_only and not (folder/name).is_file():
            continue
        trace, trace_sha = read_trace(folder, row, digest(doc))
        target = root / name
        if target.exists():
            prior = json.loads(gzip.decompress(target.read_bytes()))
            require(prior['trace_sha256'] == trace_sha and prior['checker_sha256'] == text_hash(Path(__file__)),
                    'cannot reuse changed source or checker')
        else:
            info = replay(trace, entries[row['variant_id']])
            info.update(id=row['id'], trace_sha256=trace_sha, checker_sha256=text_hash(Path(__file__)))
            partial = target.with_suffix(f'.{os.getpid()}.partial')
            with partial.open('xb') as f:
                f.write(gzip.compress(encode(info), mtime=0))
            os.link(partial, target)
            partial.unlink()
            print(row['id'], 'exact', info['steps'], flush=True)
        count += 1
    require(args.available_only or count == 21, 'partial replay')
    print(args.suite, 'verified', count)


if __name__ == '__main__':
    main()
