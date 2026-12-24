"""Registered 07c lockstep runs. Policy and replay each run in their own process."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile

import numpy as np

from dev_home import DEV, HERE, PAIRS, LIB, SHARED, LAYOUTS, require, source
from dev_visibility import baseline
from dev_views import handover, open_scene, tensors, digests
from dev_collect import policy_tensors
from dev_corpus import HORIZON, digest_file
from factor_data import write
from factor_eval_spec import BASELINES, CLEAN_ASSET_ID, asset_id, clean_sentinel, dev_keys, instruction, run_keys
from factor_model import BACKBONE
from factor_audit import validate

sys.path[:0] = [str(SHARED.parents[1]/'scripts')] + [str(SHARED/f'codex-{d}') for d in ('004','003','002','021')]
import vla_diag as v
from auditable_verifier import filter_policy_observation
from motion_trace import motion_trace


def bind(args):
    require((args.arm, args.seed, args.step) in run_keys(), 'Unknown policy')
    require('DIAG_SNAPSHOT' not in os.environ, 'Ambiguous snapshot')
    if args.arm in BASELINES:
        weight = BACKBONE['model.safetensors']
    else:
        folder = args.training / f'{args.seed}-{args.arm}'
        report = json.loads((folder / 'complete.json').read_bytes())
        log = validate(report, args.arm, args.seed, args.corpus_sha, 1200)
        entry, = [r for r in log['snapshots'] if r['step'] == args.step]
        weight = entry['weights']
        path = folder/f'weights-{args.step}.safetensors'
        require(digest_file(path) == weight, 'Checkpoint binding')
        os.environ['DIAG_SNAPSHOT'] = str(path.resolve(strict=True))
    os.environ.update(SMOLVLA_LIBERO=str(args.base.resolve(strict=True)), DIAG_ROUTE=args.arm[:2], DIAG_SHA256=weight)
    return weight


def rollout(env, states, key, ref, *, policy=None, actions=None):
    import audit
    import oracle
    import score21
    require((policy is None) != (actions is None), 'Cannot mix control and replay')
    text = instruction(key)
    t, i, layout, letter = key
    obs, ids, start = handover(env, states, t, i, layout)
    require(start == ref[0], '06c handover mismatch')
    if actions is None:
        require(digests(tensors(obs)) == ref[1:], '06d RGB or raw state mismatch')
        initial = digests([policy_tensors(obs)[1]])[0]
        policy.reset()
    else:
        require(actions.shape == (HORIZON, 7) and actions.dtype == np.float32 and
                np.isfinite(actions).all() and np.abs(actions).max() <= 1, 'Invalid actions')
    a, b = names = [DEV[j] + '_1' for j in (t, PAIRS[t])]
    target = names[int(letter == 'B')]
    other = names[int(letter == 'A')]
    body = ids[int(letter == 'B')]
    d = env.sim.data._data
    t0, z0 = float(d.time), float(d.xpos[body,2])
    hand = env.env.robots[0].eef_site_id
    basket = env.sim.model._model.site('basket_1_contain_region').id
    fingers = oracle.Fingers(env)
    flags, contacts, goals, partner, executed, xyzs = [], [], [], [], [], []
    first, first_t = 'none', None
    state_trace = sha256()
    calls = 0
    for j in range(HORIZON):
        if actions is None:
            public = filter_policy_observation(obs, instruction=text, steps=j, max_steps=HORIZON)
            reply = policy.infer_step(public)
            calls += int(reply['replan_called'])
            action = reply['action']
        else:
            action = actions[j]
        executed.append(action.copy())
        obs, _, _, _ = env.step(action.copy())
        env.sim.forward()
        audit.healthy(env)
        require(abs(float(d.time)-t0-(j+1)/20) < 1e-7, 'Clock drift')
        mask, stable = fingers.observe()
        if stable and first_t is None:
            first = 'A' if stable == [a] else 'B' if stable == [b] else 'other'
            first_t = j+1
        goal = audit.inside(env, target)
        goals.append(goal)
        partner.append(audit.inside(env, other))
        xyz = d.xpos[body].copy()
        xyzs.append([xyz])
        lift = target in stable and xyz[2] - z0 >= .050
        carry = lift and np.linalg.norm(xyz[:2] - d.site_xpos[basket, :2]) <= .050
        bits = (np.linalg.norm(xyz - d.site_xpos[hand]) <= .100, target in mask, target in stable,
                lift, carry, goal, goal and not mask)
        flags.append(sum(int(bit) << k for k, bit in enumerate(bits)))
        contacts.append(dict(mask))
        state_trace.update(np.asarray(env.get_sim_state(), dtype='<f8').tobytes())
        state_trace.update(bytes((flags[-1], int(partner[-1]))))
    scores = score21.score(flags, contacts, target)
    motion = motion_trace([target], [z0], xyzs, contacts, goals, {})
    array = np.stack(executed)
    result = dict(key=list(key), first=first, first_t=first_t, score=scores,
                  partner_terminal=all(partner[-10:]), partner_clear=not any(partner[-10:]), motion=motion,
                  handover=start, terminal=audit.state_hash(env.get_sim_state()), physics=state_trace.hexdigest(),
                  actions=sha256(array.tobytes()).hexdigest(), horizon=len(flags))
    if actions is not None:
        return result
    require(calls == 24, 'Expected H=10 for 235 steps')
    return result, array, initial


_CPU = None


def replay(key, ref, actions):
    global _CPU
    require(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'Headless replay only')
    import audit
    task = key[0]
    if _CPU is None:
        name, _, states = source(task)
        _CPU = task, audit.make_env(name), states
    require(_CPU[0] == task, 'One task per CPU worker')
    return rollout(_CPU[1], _CPU[2], key, ref, actions=actions)


def save_result(out, pending):
    live, initial, future = pending
    require(live == future.result(timeout=240), 'Nonidentical CPU replay')
    row = dict(live, state8=initial, cpu=True)
    with out.open('a', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(row, sort_keys=True, allow_nan=False, separators=(',', ':'))+'\n')
    print('verified', *row['key'], flush=True)


def evaluate_dev(args, policy, egl):
    require(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'Hide GPU from CPU process')
    refs = baseline()
    out = args.out/'dev.jsonl'
    require(not out.exists(), 'Use a fresh ledger')
    for t in range(3):
        env, states = open_scene(t, resolved_egl=egl)
        try:
            with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context('spawn')) as pool:
                pending = None
                for key in dev_keys(args.arm):
                    if key[0] != t:
                        continue
                    _, i, layout, letter = key
                    ref = refs[t,i][LAYOUTS.index(layout)]['AB'.index(letter)][:4]
                    live, acts, initial = rollout(env, states, key, ref, policy=policy)
                    if pending is not None:
                        save_result(out, pending)
                    pending = live, initial, pool.submit(replay, key, ref, acts)
                save_result(out, pending)
        finally:
            env.close()
    return digest_file(out)


def run(args):
    require(__debug__ and not args.out.exists(), 'Fresh evaluation required')
    require(asset_id(LIB) == CLEAN_ASSET_ID, 'Changed sentinel assets')
    weight = bind(args)
    args.adapter = HERE/'factor_policy.py'
    args.out.mkdir(parents=True, exist_ok=False)
    os.environ.update(MUJOCO_GL='egl', PYOPENGL_PLATFORM='egl', __GL_THREADED_OPTIMIZATIONS='0')
    with v.device(args.gpu):
        egl = v.resolve_egl_device(args.gpu)
        os.environ.update(MUJOCO_EGL_DEVICE_ID=str(egl), CUDA_VISIBLE_DEVICES='')
        with v.worker(args) as policy:
            require(policy.info['interface']['revision'] == weight and
                    policy.info['interface']['name'] == 'SmolVLA-dev-'+args.arm[:2], 'Worker identity')
            policy.smoke_check()
            dev = evaluate_dev(args, policy, egl)
            from run_multimodel_core_and_pace import run_core560_shard
            with tempfile.TemporaryDirectory(dir=args.out) as tmp:
                run_core560_shard(policy, policy.spec, dict(episodes=clean_sentinel()), args.out/'clean.jsonl',
                                  args.out/'replay.json', num_shards=1, shard_id=0, scratch_dir=Path(tmp),
                                  egl_gpu_id=egl, record_motion=True)
    write(args.out/'run.json', dict(schema='dev-factor-rollout-v1', arm=args.arm, step=args.step,
          seed=args.seed, weights=weight, adapter=policy.info, corpus=args.corpus_sha, dev=dev,
          clean=digest_file(args.out/'clean.jsonl'), replay=digest_file(args.out/'replay.json')))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('base','training','out'):
        p.add_argument('--'+name, required=True, type=Path)
    for name in ('gpu','step','seed'):
        p.add_argument('--'+name, required=True, type=int)
    for name in ('arm','corpus-sha','worker-python'):
        p.add_argument('--'+name, required=True)
    run(p.parse_args())
