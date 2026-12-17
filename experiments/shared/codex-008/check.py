"""Development-only physics gates. No learned agent, evaluator labels never enter requests."""
import argparse
import json
import os
from pathlib import Path
import sys

import numpy as np

from bridge import Bridge, INPUTS

HERE = Path(__file__).resolve().parent
SEVEN = HERE.parent / 'codex-007'
sys.path.insert(0, str(SEVEN))
from process import Observer, ev


def check(env, row, ref, state, trusted, baseline, actions, block):
    obs, handover, _ = ev.restore(env, ref, row, state, trusted)
    from OpenGL import GL
    assert b'RTX 5090' in GL.glGetString(GL.GL_RENDERER)
    assert list(INPUTS) == ev.INPUTS
    observer, detector = Observer(), ev.Fingers(env)
    observer.start(env, row)
    other = row['B'] if row['A'] == row['target'] else row['A']
    executed, done_t, tail = [], None, 0

    def step(action):
        nonlocal done_t, tail
        executed.append(action.copy())
        new, _, done, _ = env.step(action)
        if done and done_t is None:
            done_t = len(executed)
        env.sim.forward()
        ev.healthy(env)
        mask, held = detector.observe()
        now = ev.inside(env, row['target']), ev.inside(env, other)
        observer.record(mask, held, now)
        tail = tail + 1 if now[0] and not mask else 0
        return new

    bridge = Bridge(row['instruction'], obs, step)
    initial = bridge.observation()
    assert set(initial) == {*INPUTS, 'instruction', 'remaining'}
    assert initial['instruction'] == row['instruction']
    matches = dict(handover=handover == baseline['handover_hash'],
                   inputs=[ev.digest(initial[k]) for k in INPUTS] == baseline['input_hashes'])
    result = dict(cell=row['cell'], block=block, matches=matches)
    if block:
        for start in range(0, ev.HORIZON, block):
            assert bridge.observation()['remaining'] == ev.HORIZON - start
            bridge.request(dict(op='actions', actions=actions[start:start+block].tolist()))
        matches.update(actions=ev.digest(np.stack(executed)) == baseline['actions_hash'],
                       events=observer.runs == baseline['runs'], done=done_t == baseline['source_done'],
                       tail=tail == baseline['tail'], stable=(tail >= 10) == baseline['stable'],
                       meter=bridge.calls * block == bridge.steps == len(executed) == ev.HORIZON)
        result.update(source_done=done_t, stable=tail >= 10)
    else:
        origin = initial['robot0_eef_pos']
        errors = []
        for goal in (origin + [.020, 0., 0.], origin):
            bridge.request(dict(op='move', xyz=goal.tolist(), grip=-1, steps=20))
            errors.append(float(np.linalg.norm(goal - bridge.observation()['robot0_eef_pos']) * 1000))
        bridge.request(dict(op='stop'))
        matches.update(position=max(errors) <= 10, stopped=bridge.stopped,
                       meter=bridge.steps == len(executed) == 40 and bridge.calls == 3)
        result.update(error_mm=errors)
    result.update(calls=bridge.calls, steps=bridge.steps, passed=all(matches.values()))
    return result


def main(archive, reference, dest):
    gpu = os.environ['CUDA_VISIBLE_DEVICES']
    assert gpu == os.environ['MUJOCO_EGL_DEVICE_ID'] and gpu.isdigit()
    assert not dest.exists()
    original = json.loads((SEVEN / 'dev/smol-0-0.json').read_bytes())['rows']
    task = original[0]['source_task']
    assert 'alphabet_soup' in task
    cells = [r for r in ev.read(ev.BASE / 'physical_v1.csv') if ev.key(r)[:2] == (task, 0)]
    assert len(cells) == len(original) == 4 and all(r['split'] == 'dev' for r in cells)
    states, _ = ev.read_source(task, cells[0])
    refs = ev.refs()
    env = ev.ControlEnv(bddl_file_name=str(ev.LIB / 'bddl_files/libero_object' / (task + '.bddl')),
                        use_camera_obs=True, has_renderer=False, has_offscreen_renderer=True,
                        hard_reset=False, control_freq=20, camera_names=list(ev.CAMERAS),
                        camera_heights=256, camera_widths=256, benchmark_distractor_pool=0,
                        image_degradation='none')
    rows = []
    try:
        with np.load(archive, allow_pickle=False) as saved, np.load(reference, allow_pickle=False) as trusted:
            for block in (1, 10, None):
                for row, base in zip(cells, original):
                    cell = row['cell']
                    assert cell == base['cell'] and base['init_index'] == 0
                    if not block and cell.endswith('B'):
                        continue
                    actions = saved[cell]
                    assert actions.shape == (280, 7) and ev.digest(actions) == base['actions_hash']
                    ref = refs[task, 0, cell.split('_')[0]]
                    rows.append(check(env, row, ref, states[0], trusted, base, actions, block))
                    print(rows[-1], flush=True)
    finally:
        env.close()
    data = dict(device=int(gpu), model=None, replay_source='007/dev/smol-0-0', rows=rows)
    with dest.open('x', encoding='utf-8') as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write('\n')
    assert len(rows) == 10 and all(r['passed'] for r in rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('archive', type=Path)
    p.add_argument('reference', type=Path)
    p.add_argument('dest', type=Path)
    args = p.parse_args()
    main(args.archive, args.reference, args.dest)
