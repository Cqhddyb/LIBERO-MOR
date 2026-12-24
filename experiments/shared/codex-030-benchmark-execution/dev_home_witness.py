"""Headless feasibility witnesses only. Never feed this teacher to a tested policy."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import os
from pathlib import Path
import sys

from dev_home import DEV, PAIRS, LAYOUTS, LIB, SHARED, grid, require, source, summarize


def witness(env, row, ids, oracle, score21, np):
    """Observe a full 004 run, scoring target-relative 007 events with 021."""
    target = row['target']
    d = env.sim.data._data
    hand = env.env.robots[0].eef_site_id
    basket = env.sim.model._model.site('basket_1_contain_region').id
    body = ids[int(target == row['B'])]
    base_z = float(d.xpos[body, 2])
    start = float(d.time)
    values, contacts, partner = [], [], []

    def observe(t, obs, action, mask, stable, now, fingers):
        require(t == len(values) + 1 and abs(d.time - start - t / 20) < 1e-7, 'clock drift')
        xyz = d.xpos[body]
        near = np.linalg.norm(xyz - d.site_xpos[hand]) <= .100
        held = target in stable
        lift = held and xyz[2] - base_z >= .050
        carry = lift and np.linalg.norm(xyz[:2] - d.site_xpos[basket, :2]) <= .050
        bits = near, target in mask, held, lift, carry, now[0], now[0] and not mask
        values.append(sum(int(bit) << j for j, bit in enumerate(bits)))
        contacts.append(dict(mask))
        partner.append(now[1])
        return False

    r = oracle.rollout(env, row, ids, on_step=observe)
    require(len(values) == oracle.HORIZON == 235, 'teacher horizon')
    s = score21.score(values, contacts, target)
    for k, event in [('held', 'grasp'), ('lifted', 'lift'), ('carried', 'carry')]:
        require(r[k] == s[event + '_first'], 'observer disagreement')
    require((r['status'] == 'pass') == (r['carried'] is not None and s['strict']), 'teacher status')
    return [r['first_grasp'], r['held'], r['lifted'], r['carried'], r['settled_frames'],
            s['strict'], not any(partner[-10:]), s['other_run3'], s['followed'], s['strict20']]


def shard(job):
    t, indices, post_wait = job
    require(type(t) is int and 0 <= t < 3 and all(type(i) is int and 20 <= i < 50 for i in indices), 'scope')
    require(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'headless CPU only')
    name, boxes, states = source(t)
    sys.path[:0] = [str(SHARED / f'codex-{d}') for d in ('004', '003', '002', '021')]
    import numpy as np
    import audit
    import check_layouts
    import oracle
    import score21
    require(audit.LIB.resolve() == LIB.resolve(), 'different simulator asset root')
    env = audit.make_env(name)
    try:
        groups = []
        for i in indices:
            state = np.asarray(states[i], dtype=np.float64)
            row = dict(A=DEV[t] + '_1', B=DEV[PAIRS[t]] + '_1', init_index=i, source_task=name)
            layouts = {}
            for layout in LAYOUTS:
                if post_wait:
                    from dev_home_wait import observe
                    ref, record = observe(env, row, state, np.asarray(boxes), layout == 'swapped')
                else:
                    ref = check_layouts.check_layout(env, row, state, np.asarray(boxes), layout == 'swapped')
                    record = {'verdict': ref['verdict']}
                layouts[layout] = record
                if record['verdict'] != 'pass':
                    continue  # Neither target is eligible. Keep the exclusion in the denominator.
                record.update(starts=[], cells={})
                for letter in 'AB':
                    request = dict(row, target=row[letter])
                    ids = audit.handover(env, ref, request, state)
                    record['starts'].append(audit.state_hash(env.get_sim_state()))
                    require(record['starts'][0] == record['starts'][-1], 'mismatched initial states')
                    if post_wait:
                        require(record['starts'][-1] == ref['handover_hash'], 'wrong handover')
                    record['cells'][letter] = witness(env, request, ids, oracle, score21, np)
            groups.append(dict(task=t, init=i, source=audit.state_hash(state), layouts=layouts))
            print(f'dev group {t}:{i}', flush=True)
        return groups
    finally:
        env.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--workers', type=int, choices=range(1, 13), default=12)
    ap.add_argument('--post-wait', action='store_true', help='v2 only: require the verified step-10 start')
    args = ap.parse_args()
    require(__debug__ and os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'disable CUDA; enable assertions')
    require(not args.out.exists(), 'use a fresh output')
    keys = grid()
    jobs = [(t, list(range(20 + j, 50, 4)), args.post_wait) for t in range(3) for j in range(4)]
    require(sorted(keys) == sorted((t, i) for t, indices, _ in jobs for i in indices), 'partition')
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        groups = [g for part in pool.map(shard, jobs) for g in part]
    groups.sort(key=lambda r: (r['task'], r['init']))
    if args.post_wait:
        from dev_home_wait import summarize_wait
        summary = summarize_wait(groups)
    else:
        summary = summarize(groups)
    report = dict(groups=groups, summary=summary)
    with args.out.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(report, f, sort_keys=True, separators=(',', ':'), allow_nan=False)
        f.write('\n')
    print(json.dumps(report['summary'], sort_keys=True))


if __name__ == '__main__':
    main()
