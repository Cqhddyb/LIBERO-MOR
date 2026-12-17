"""Replay the 18 E3 endpoint discrepancies, without loading either learned policy."""
import argparse
from collections import Counter
import csv
import json
import os
from pathlib import Path

import numpy as np

from handoff import HERE, Observer, ev, pixels


def replay(env, table, case, folder, refs, vectors):
    i, idx = int(case['task']), int(case['init'])
    name, cell = case['model'], case['cell']
    task = sorted({k[0] for k in table})[i]
    row = table[task, idx, cell]
    assert row['split'] == 'diagnostic'
    stem = f'{name}-{i}-{idx}-165'
    src = json.loads((folder / (stem+'.json')).read_bytes())
    expected, = (r for r in src['rows'] if r['cell'] == cell)
    assert not expected['stable'] and expected['target'] == row['target']
    with np.load(folder / f'oracle-{i}-{idx}-0.npz', allow_pickle=False) as f:
        prefix = f[cell][:165]
    with np.load(folder / (stem+'.npz'), allow_pickle=False) as f:
        suffix = f[cell]
    assert prefix.shape == (165, 7) and suffix.shape == (115, 7)
    states, _ = ev.read_source(task, row)
    ref = refs[task, idx, cell.split('_')[0]]
    obs, initial, _ = ev.restore(env, ref, row, states[idx], vectors)
    checkpoint = expected['checkpoints']['165']
    checks = dict(prefix=ev.digest(prefix) == checkpoint['prefix'], suffix=ev.digest(suffix) == expected['actions'],
                  initial=initial == expected['initial'] and pixels(obs) == expected['inputs'])
    trace, detector = Observer(), ev.Fingers(env)
    trace.start(env, row)
    target = row['target']
    other = row['B'] if target == row['A'] else row['A']
    frames = []
    for t, action in enumerate([*prefix, *suffix], 1):
        obs, _, _, _ = env.step(action)
        env.sim.forward()
        ev.healthy(env)
        mask, held = detector.observe()
        now = ev.inside(env, target), ev.inside(env, other)
        trace.record(mask, held, now)
        if t == 165:
            checks.update(state=ev.state_hash(env.get_sim_state()) == checkpoint['state'],
                          inputs=pixels(obs) == checkpoint['inputs'])
        if t > 270:
            frames.append(dict(t=t, inside=now[0], contacts=sorted(mask)))
    checks['events'] = trace.runs == expected['runs']
    result = dict(model=name, task=i, init=idx, cell=cell, category=case['category'], target=target, checks=checks)
    if all(checks.values()):
        counts = Counter(k for frame in frames for k in frame['contacts'])
        assert counts and all(frame['inside'] for frame in frames)
        assert (target in counts) == (case['category'] == 'target_touch')
        result.update(frames=frames, counts=counts)
    return result


def main(args):
    assert ev.torch.cuda.get_device_name().endswith('RTX 5090')
    assert os.environ['CUDA_VISIBLE_DEVICES'] == os.environ['MUJOCO_EGL_DEVICE_ID']
    with (HERE / 'endpoint.csv').open(encoding='utf-8') as f:
        cases = [r for r in csv.DictReader(f) if r['stage'] == 'e3' and r['category'] != 'stable']
    assert len(cases) == 18
    table = {ev.key(r): r for r in ev.read(ev.BASE / 'physical_v1.csv')}
    task = sorted({k[0] for k in table})[args.task]
    refs = ev.refs()
    env = ev.ControlEnv(bddl_file_name=str(ev.LIB / 'bddl_files/libero_object' / (task+'.bddl')),
                        use_camera_obs=True, has_renderer=False, has_offscreen_renderer=True,
                        hard_reset=False, control_freq=20, camera_names=list(ev.CAMERAS),
                        camera_heights=256, camera_widths=256, benchmark_distractor_pool=0,
                        image_degradation='none')
    rows = []
    try:
        with np.load(args.reference, allow_pickle=False) as vectors:
            for case in cases:
                if int(case['task']) == args.task:
                    result = replay(env, table, case, args.folder, refs, vectors)
                    print(case['model'], case['cell'], result.get('counts', result['checks']), flush=True)
                    rows.append(result)
    finally:
        env.close()
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(rows, f, indent=2, allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('task', type=int, choices=range(3, 7))
    parser.add_argument('folder', type=Path)
    parser.add_argument('reference', type=Path)
    parser.add_argument('output', type=Path)
    main(parser.parse_args())
