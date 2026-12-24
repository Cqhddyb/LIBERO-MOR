"""A dev-only input screen. No prediction, collection of images or policy score."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

from dev_home import DEV, PAIRS, HERE, LIB, SHARED, LAYOUTS, pinned, require, source
from dev_home_wait import check_wait

WAIT = '7d547de1291b680330d8a2e95eb27f8ff9ebb52fc0fb72efac0a7e2c500d139e'
VIEWS = ('agentview', 'robot0_eye_in_hand')


def reference():
    doc = json.loads(pinned(HERE / 'dev_home_wait.json', WAIT))
    summary = check_wait(doc)
    require(sum(len(s['eligible']) for s in summary['counts'].values()) == 90, 'not 90 verified groups')
    return {(r['task'], r['init']): [r['layouts'][k]['timing']['handover_hash'] for k in LAYOUTS]
            for r in doc['groups']}


def open_scene(task, *, resolved_egl=None):
    name, _, states = source(task)  # Reject any other source before opening a simulator.
    sys.path[:0] = [str(SHARED / s) for s in ('vla-diag-multimodel-and-pace', 'codex-004', 'codex-003')]
    from expansion_contract import resolve_egl_device
    if resolved_egl is None:
        gpu = int(os.environ['CUDA_VISIBLE_DEVICES'])
        egl = resolve_egl_device(gpu)
        os.environ.update(MUJOCO_EGL_DEVICE_ID=str(egl), CUDA_VISIBLE_DEVICES='')
    else:
        egl = resolved_egl
        require(type(egl) is int and egl >= 0 and os.environ.get('MUJOCO_EGL_DEVICE_ID') == str(egl)
                and os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'Inconsistent EGL binding')
    import audit
    from check_layouts import ControlEnv
    require(audit.LIB.resolve() == LIB.resolve() and audit.CAMERAS == VIEWS, 'asset root or view drift')
    env = ControlEnv(bddl_file_name=str(LIB / 'bddl_files/libero_object' / (name + '.bddl')),
                     use_camera_obs=True, has_renderer=False, has_offscreen_renderer=True, hard_reset=False,
                     control_freq=20, camera_names=list(VIEWS), camera_heights=256, camera_widths=256,
                     benchmark_distractor_pool=0, image_degradation='none', render_gpu_device_id=egl)
    return env, states


def handover(env, states, task, init, layout):
    import audit
    import numpy as np
    require(type(task) is int and task in range(3) and type(init) is int and init in range(20, 50)
            and layout in LAYOUTS, 'dev scope')
    names = [DEV[j] + '_1' for j in (task, PAIRS[task])]
    off, ids = audit.target_addresses(env.sim.model._model, names)
    state = np.array(states[init], dtype=np.float64)
    xy = 1 + off[:, None] + np.arange(2)
    if layout == 'swapped':
        state[xy] = state[xy[::-1]]
    env.seed(init)
    env.reset()
    env.set_wait_phase(True)
    env.set_init_state(state)
    np.testing.assert_array_equal(env.get_sim_state(), state)
    for t in range(11):
        if t:
            obs, _, done, _ = env.step(np.array([0.] * 6 + [-1.], dtype=np.float32))
            require(not done, 'unexpected early goal')
            if t == 10:
                env.set_wait_phase(False)
                obs = env.on_wait_complete(obs)
        env.sim.forward()
        audit.healthy(env)
        require(not any(audit.inside(env, n) for n in names), 'already in goal')
    return obs, ids, audit.state_hash(env.get_sim_state())


def visible(env, obs, camera, ids):
    """A direct RGB rerender must match (up to row order); never guess alignment."""
    import mujoco
    import numpy as np
    opts = dict(width=256, height=256, camera_name=camera)
    rgb = env.sim.render(**opts)
    if not any(np.array_equal(obs[camera + '_image'], a) for a in (rgb, rgb[::-1])):
        return None
    seg = env.sim.render(**opts, segmentation=True)
    if seg.shape != (256, 256, 2):
        return None
    model = env.sim.model._model
    geoms = seg[..., 1][seg[..., 0] == int(mujoco.mjtObj.mjOBJ_GEOM)]
    if not geoms.size or np.any(geoms < 0) or np.any(geoms >= model.ngeom):
        return None
    bodies = model.geom_bodyid[geoms]
    return [int((bodies == body).sum()) for body in ids]


def tensors(obs):
    import numpy as np
    from smolvla_external import image, state8
    images = [image(obs, view + '_image') for view in VIEWS]
    require(all(a.dtype == np.uint8 and a.shape == (3, 256, 256) and a.std() > 1 for a in images)
            and not np.array_equal(*images), 'invalid camera')
    state = state8(obs)
    require(state.shape == (8,) and np.isfinite(state).all(), 'invalid state')
    return images + [state]


def digests(values):
    return [sha256(a.tobytes()).hexdigest() for a in values]


def measure(task):
    import numpy as np
    ref = reference()
    require(__debug__ and type(task) is int and task in range(3), 'scope and assertions')
    env, states = open_scene(task)
    try:
        from OpenGL import GL
        groups = []
        for i in range(20, 50):
            records, inputs = [], []
            for layout in LAYOUTS:
                pair = []
                for letter in 'AB':  # The language selector is outside the physical environment.
                    obs, ids, start = handover(env, states, task, i, layout)
                    require('RTX 5090' in GL.glGetString(GL.GL_RENDERER).decode(), 'unexpected renderer')
                    values = tensors(obs)
                    if letter == 'A':
                        inputs.append(values)
                    pair.append([start, *digests(values), *[visible(env, obs, v, ids) for v in VIEWS]])
                records.append(pair)
            delta = [int(np.any(a != b, axis=0).sum()) for a, b in zip(*inputs) if a.ndim == 3]
            groups.append(dict(task=task, init=i, records=records, changed_pixels=delta))
            print(task, i, [r[0] == r[1] for r in records], delta, flush=True)
        require(len(ref) == 90, 'source grid')
        return groups
    finally:
        env.close()


def summarize(groups):
    expected = reference()
    checks = {'matched_start': 0, 'same_input': 0, 'same_proprio_across_layouts': 0}
    change = [[], []]
    visible_count = [[], []]
    for g in groups:
        t, i = g['task'], g['init']
        require(type(t) is int and type(i) is int and (t, i) in expected and
                set(g) == {'task', 'init', 'records', 'changed_pixels'}, 'unexpected group')
        starts = expected.pop((t, i))
        records = g['records']
        require(len(records) == len(g['changed_pixels']) == 2, 'layout or view count')
        for pair, start in zip(records, starts):
            a, b = pair
            for row in pair:
                require(len(row) == 6 and all(re.fullmatch('[0-9a-f]{64}', x) for x in row[:4]), 'hashes')
                checks['matched_start'] += int(start == row[0])
                for pixels in row[4:]:
                    require(pixels is None or (len(pixels) == 2 and all(type(n) is int and n >= 0
                            for n in pixels) and sum(pixels) <= 65536), 'pixel counts')
            checks['same_input'] += int(a[1:4] == b[1:4])
            for j in range(2):
                if a[4+j] is not None and a[4+j] == b[4+j] and a[1+j] == b[1+j]:
                    visible_count[j].append(a[4+j])
        x, y = records[0][0], records[1][0]
        checks['same_proprio_across_layouts'] += int(x[3] == y[3])
        for j, n in enumerate(g['changed_pixels']):
            require(type(n) is int and 0 <= n <= 65536 and (n == 0) == (x[j+1] == y[j+1]), 'pixel delta')
            change[j].append(n)
    require(not expected, 'missing source group')
    views = {}
    for j, name in enumerate(VIEWS):
        counts, diff = visible_count[j], change[j]
        views[name] = dict(changed=sum(n > 0 for n in diff), min_change=min(diff), max_change=max(diff),
                           aligned_layouts=len(counts), both_visible=sum(min(p) > 0 for p in counts),
                           min_target_pixels=min((min(p) for p in counts), default=None))
    ok = checks['matched_start'] == 360 and checks['same_input'] == 180 and min(change[0]) > 0
    return dict(schema='dev-input-v1', wait_sha256=WAIT, eligible_input=ok, groups=len(groups),
                checks=checks, views=views, policy_evaluated=False, training_authorized=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--task', type=int, choices=range(3))
    p.add_argument('--join', nargs=3, type=Path)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    if args.task is None and not args.join:
        doc = json.loads((args.out or HERE / 'dev_views.json').read_bytes())
        result = summarize(doc['groups'])
        require(doc['summary'] == result, 'summary mismatch')
        print(json.dumps(result, indent=2))
        return
    require(args.out and not args.out.exists() and (args.task is None) == bool(args.join), 'fresh output')
    if args.join:
        rows = [g for part in args.join for g in json.loads(part.read_bytes())]
        doc = dict(groups=rows, summary=summarize(rows))
        print(json.dumps(doc['summary']))
    else:
        doc = measure(args.task)
    with args.out.open('x', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f, sort_keys=True, separators=(',', ':'), allow_nan=False)
        f.write('\n')


if __name__ == '__main__':
    main()
