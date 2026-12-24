"""Dev-only follow-up: pair geom IDs at the camera call, not after a later forward()."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from unittest.mock import patch

from dev_home import DEV, HERE, LAYOUTS, PAIRS, pinned, require
import dev_views as views

INPUT = '153f8159bf70e31fbfb3dd88c90918776ee11689a5f36dff1888b48bf5b3fc32'


def baseline():
    doc = json.loads(pinned(HERE / 'dev_views.json', INPUT))
    require(views.summarize(doc['groups']) == doc['summary'] and doc['summary']['eligible_input'], 'baseline')
    return {(r['task'], r['init']): r['records'] for r in doc['groups']}


def snapshot(env, states, t, i, layout):
    import audit
    import mujoco
    import numpy as np
    sim = env.sim
    model = sim.model._model
    _, ids = audit.target_addresses(model, [DEV[j] + '_1' for j in (t, PAIRS[t])])
    render = sim.render
    samples = {k: [] for k in views.VIEWS}
    step = env.step
    calls = 0

    def capture(*args, **kw):
        rgb = render(*args, **kw)
        cam = kw.get('camera_name')
        if cam not in samples or kw.get('depth') or kw.get('segmentation'):
            return rgb
        seg = render(*args, **dict(kw, segmentation=True))
        duplicate = render(*args, **kw)
        if not np.array_equal(rgb, duplicate) or seg.shape != (256, 256, 2):
            return rgb
        geoms = seg[..., 1][seg[..., 0] == int(mujoco.mjtObj.mjOBJ_GEOM)]
        if geoms.size and geoms.min() >= 0 and geoms.max() < model.ngeom:
            counts = [int((model.geom_bodyid[geoms] == body).sum()) for body in ids]
            samples[cam].append((rgb.copy(), counts))
        return rgb

    def final_step(action):
        nonlocal calls
        calls += 1
        if calls != 10:
            return step(action)
        with patch.object(sim, 'render', capture):
            return step(action)

    with patch.object(env, 'step', final_step):
        obs, actual_ids, start = views.handover(env, states, t, i, layout)
    require(calls == 10 and ids == actual_ids and sim is env.sim, 'wrong exposure or object')
    metrics = []
    for cam, items in samples.items():
        matches = {tuple(counts) for rgb, counts in items if any(
            np.array_equal(obs[cam + '_image'], a) for a in (rgb, rgb[::-1]))}
        metrics.append(list(next(iter(matches))) if len(matches) == 1 else None)
    return [start, *views.digests(views.tensors(obs)), *metrics]


def measure(t):
    require(__debug__ and type(t) is int and t in range(3), 'scope')
    ref = baseline()
    env, states = views.open_scene(t)
    try:
        from OpenGL import GL
        groups = []
        for i in range(20, 50):
            records = []
            for k, layout in enumerate(LAYOUTS):
                pair = [snapshot(env, states, t, i, layout) for _ in 'AB']
                require('RTX 5090' in GL.glGetString(GL.GL_RENDERER).decode(), 'renderer')
                require([r[:4] for r in pair] == [r[:4] for r in ref[t, i][k]], 'changed original observation')
                records.append([r[4:] for r in pair])
            groups.append(dict(task=t, init=i, pixels=records))
            print(t, i, records, flush=True)
        return groups
    finally:
        env.close()


def summarize(groups):
    expected = baseline()
    totals = {cam: [] for cam in views.VIEWS}
    for g in groups:
        key = g['task'], g['init']
        require(all(type(x) is int for x in key) and key in expected and
                set(g) == {'task', 'init', 'pixels'} and len(g['pixels']) == 2, 'grid drift')
        expected.pop(key)
        for a, b in g['pixels']:
            require(len(a) == len(b) == 2, 'views')
            for name, x, y in zip(views.VIEWS, a, b):
                for counts in (x, y):
                    require(counts is None or (len(counts) == 2 and all(type(n) is int and n >= 0
                            for n in counts) and sum(counts) <= 65536), 'segmentation')
                if x is not None and x == y:
                    totals[name].append(min(x))
    require(not expected, 'incomplete grid')
    return dict(schema='dev-exposure-v1', input_sha256=INPUT, groups=len(groups), training_authorized=False,
                views={name: dict(layouts=180, aligned=len(c), both_visible=sum(n > 0 for n in c),
                                  min_target_pixels=min(c, default=None), unverified=180-len(c))
                       for name, c in totals.items()})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--task', type=int, choices=range(3))
    p.add_argument('--join', nargs=3, type=Path)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    if args.task is None and not args.join:
        data = json.loads((args.out or HERE / 'dev_visibility.json').read_bytes())
        result = summarize(data['groups'])
        require(data['summary'] == result, 'summary mismatch')
        print(json.dumps(result, indent=2))
    else:
        require(args.out and not args.out.exists() and (args.task is None) == bool(args.join), 'fresh output')
        if args.join:
            rows = [g for part in args.join for g in json.loads(part.read_bytes())]
            data = dict(groups=rows, summary=summarize(rows))
            print(json.dumps(data['summary']))
        else:
            data = measure(args.task)
        with args.out.open('x', encoding='utf-8', newline='\n') as f:
            json.dump(data, f, sort_keys=True, separators=(',', ':'), allow_nan=False)
            f.write('\n')
