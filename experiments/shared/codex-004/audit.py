"""Export trusted baseline states, or audit another platform and its EGL views."""
import argparse
import csv
import json
from pathlib import Path
import platform
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'codex-003'
sys.path[:0] = [str(BASE), str(HERE.parent / 'codex-002')]
from check_layouts import (LIB, digest, load_groups, make_env, read_source, state_hash,
                           target_addresses, version)

CAMERAS = ('agentview', 'robot0_eye_in_hand')


def refs():
    with (BASE / 'wait_layouts.csv').open(encoding='utf-8') as f:
        result = {(r['task'], int(r['index']), r['layout']): r for r in csv.DictReader(f)}
    assert len(result) == 200
    return result


def inside(env, name):
    return bool(env.env._eval_predicate(['in', name, 'basket_1_contain_region']))


def healthy(env):
    if np.any(env.sim.data._data.warning.number) or not np.isfinite(env.get_sim_state()).all():
        raise RuntimeError('MuJoCo warning or invalid state')


def handover(env, ref, row, source):
    names = row['A'], row['B']
    off, ids = target_addresses(env.sim.model._model, names)
    xy = 1 + off[:, None] + np.arange(2)
    state = source.copy()
    if ref['layout'] == 'swapped':
        state[xy] = source[xy[::-1]]
    assert state_hash(state) == ref['layout_hash'] and state_hash(source) == ref['source_hash']
    env.seed(int(row['init_index']))
    env.reset()
    env.set_wait_phase(True)
    env.set_init_state(state)
    np.testing.assert_array_equal(env.get_sim_state(), state)
    for step in range(11):
        if step:
            obs, _, done, _ = env.step(np.array([0., 0., 0., 0., 0., 0., -1.], dtype=np.float32))
            assert not done
            if step == 10:
                env.set_wait_phase(False)
                env.on_wait_complete(obs)
        env.sim.forward()
        healthy(env)
        assert not any(inside(env, n) for n in names)
    return ids


def views(env):
    from robosuite.utils.binding_utils import MjRenderContextOffscreen
    from OpenGL import GL
    if env.sim._render_context_offscreen is None:
        MjRenderContextOffscreen(env.sim, device_id=-1)
    images = {name: env.sim.render(width=224, height=224, camera_name=name)[::-1].copy()
              for name in CAMERAS}
    gpu = GL.glGetString(GL.GL_RENDERER).decode()
    assert 'RTX 4090' in gpu or 'RTX 5090' in gpu
    assert all(x.shape == (224, 224, 3) and x.dtype == np.uint8 and x.std() > 1
               for x in images.values())
    assert not np.array_equal(*images.values())
    return gpu, images


def audit(mode, path):
    with (BASE / 'summary.json').open(encoding='utf-8') as f:
        spec = json.load(f)
    for package, expected in spec['packages'].items():
        assert version(package) == expected, package
    for name, expected in spec['xml_sha256'].items():
        assert digest((LIB / 'assets' / name).read_bytes()) == expected, name
    groups, reference = load_groups(), refs()
    vectors = {} if mode == 'export' else np.load(path, allow_pickle=False)
    rows = []
    for task in sorted({t for t, i in groups}):
        print(task, flush=True)
        states, _ = read_source(task, groups[task, 0]['original_A'])
        env = make_env(task)
        try:
            for i in range(10):
                for layout in ('original', 'swapped'):
                    key = f'{task}_{i}_{layout}'
                    ref = reference[task, i, layout]
                    handover(env, ref, groups[task, i][layout + '_A'], states[i])
                    actual = env.get_sim_state().copy()
                    if mode == 'export':
                        vectors[key] = actual
                    assert state_hash(vectors[key]) == ref['handover_hash']
                    diff = np.abs(actual - vectors[key])
                    assert diff.max() <= 1e-6, (key, diff.argmax(), diff.max())
                    if mode == 'audit' and not rows:
                        gpu, images = views(env)
                        cameras = {name: {'sha256': digest(img.tobytes()), 'std': float(img.std())}
                                   for name, img in images.items()}
                        np.testing.assert_array_equal(env.get_sim_state(), actual)
                    rows.append(dict(task=task, index=i, layout=layout,
                                     handover_hash=state_hash(actual), max_abs=float(diff.max()),
                                     exact=int(state_hash(actual) == ref['handover_hash'])))
        finally:
            env.close()
    assert len(rows) == len(vectors) == 200
    if mode == 'export':
        np.savez(path, **vectors)
        return
    with (HERE / 'handover.csv').open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    summary = dict(platform=platform.system(), python=platform.python_version(), gpu=gpu,
                   cameras=cameras, packages=spec['packages'], xml=len(spec['xml_sha256']),
                   layouts=len(rows), exact=sum(r['exact'] for r in rows),
                   max_abs=max(r['max_abs'] for r in rows))
    print(summary)
    (HERE / 'audit.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('export', 'audit'))
    parser.add_argument('vectors', type=Path)
    args = parser.parse_args()
    audit(args.mode, args.vectors)
