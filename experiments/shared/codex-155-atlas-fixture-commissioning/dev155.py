"""Unscored CPU-only controller development. No policy packets and no action on a test start."""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-144-atlas-inward-fixtures'))
import gate144 as geom
from gate144 import art, g, encode, need, read, save, sha

CASES = (
    ('wooden', 0, 'none', True, 'open_top'),
    ('wooden', 3, 'none', True, 'open_middle'),
    ('white',  1, 'none', False, 'open_bottom'),
    ('wooden', 2, 'top', False, 'close_top'),
    ('wooden', 3, 'middle', False, 'close_middle'),
    ('wooden', 0, 'bottom', True, 'close_bottom'),
    ('white',  1, 'none', False, 'on'),
    ('wooden', 0, 'none', True, 'off'),
)


@lru_cache(None)
def roster():
    old = {(s.scene.id, s.layout) for s, _ in geom.panels()}
    candidates = set(read(g.ATLAS/'fixture_census.json', g.CENSUS)['eligible_ids'])
    rows = []
    for cab, layout, opened, active, op in CASES:
        scene = art.Scene('main', cab+'_cabinet', 'white_yellow_mug')
        s = geom.Inward(scene, layout, opened, active)
        need((scene.id, layout) not in old and s.source.id in candidates, 'not a development start')
        pair = (op if art.axis(op) < 3 else 'open_top', 'off' if active else 'on')
        meta, _ = s.compile((op,))
        need(pair in s.programs(), 'invalid event pair')
        rows.append((s, pair, op, meta))
    need(len({x[0].id for x in rows}) == len({x[3]['seed'] for x in rows}) == 6 and
         len({x[2] for x in rows}) == 8, 'development roster drift')
    return tuple(rows)


def stack(folder):
    folder.mkdir(parents=True)
    need(g.configure(folder) == g.prior()['stack'], 'simulator stack changed')
    g.assets()


def tcp(env):
    d = env.sim.data._data
    site = env.env.robots[0].eef_site_id
    return d.site_xpos[site].copy(), d.site_xmat[site].reshape(3, 3).copy()


def landmarks(env, row):
    """Read collision handles, not a rendered visual mesh or the cabinet body."""
    m, d = env.sim.model._model, env.sim.data._data
    robot = env.env.robots[0]
    pos, rot = tcp(env)
    pads = [i for i in range(m.ngeom) if (m.geom(i).name or '').endswith('_pad_collision')]
    need(len(pads) == 2, 'expected two pads')
    need(np.allclose(robot.controller.output_max, [.05]*3+[.5]*3) and
         np.allclose(robot.controller.output_min, [-.05]*3+[-.5]*3), 'unexpected OSC scale')
    joints = [np.flatnonzero(m.jnt_qposadr == x).item() for x in row['state']['joints']]
    handles = []
    for j in joints[:3]:
        hits = [k for k in np.flatnonzero(m.geom_bodyid == m.jnt_bodyid[j])
                if m.geom_group[k] == 0 and -.12 < m.geom_pos[k, 1] < -.095 and
                .035 < max(m.geom_size[k]) < .055]
        need(len(hits) == 1, 'ambiguous drawer handle')
        handles.append(d.geom_xpos[hits[0]].tolist())
    knob = joints[-1]
    need(np.allclose(d.xaxis[knob], [0., 0., 1.]), 'unexpected stove axis')
    return dict(tcp=pos.tolist(), orientation=rot.tolist(), pads_local=((d.geom_xpos[pads]-pos) @ rot).tolist(),
                handles=handles, knob=d.xanchor[knob].tolist(),
                knob_basis=d.xmat[m.jnt_bodyid[knob]].reshape(3, 3).tolist())


def check(i, row):
    s, _, op, meta = roster()[i]
    need(set(row) == {'state', 'geometry', 'marks'} and row['state']['request_id'] == meta['request_id'], 'wrong row')
    need(not g.gate.checks(s, (op,), row['state']) and not row['geometry']['contacts'] and
         np.allclose(row['geometry']['axes'], [0, s.side, 0]), 'handover failed')
    marks = row['marks']
    sizes = dict(tcp=(3,), orientation=(3, 3), pads_local=(2, 3), handles=(3, 3), knob=(3,), knob_basis=(3, 3))
    need(set(marks) == set(sizes), 'geometry channels')
    for name, shape in sizes.items():
        x = np.array(marks[name])
        need(x.shape == shape and x.dtype.kind == 'f' and np.isfinite(x).all(), 'invalid landmarks')
    for name in ('orientation', 'knob_basis'):
        r = np.array(marks[name])
        need(np.allclose(r.T @ r, np.eye(3)) and np.isclose(np.linalg.det(r), 1.), 'nonrotation')
    return row


def verify(rows):
    starts = {}
    for i, ((s, _, _, _), row) in enumerate(zip(roster(), rows, strict=True)):
        check(i, row)
        key = encode(dict(row, state=dict(row['state'], request_id=None)))
        need(starts.setdefault(s.id, key) == key, 'same physical start changed across requests')
    need(len({*starts.values()}) == 6, 'unexpected duplicate reset')
    return sha(encode(rows))


def reset(i, folder):
    s, _, op, _ = roster()[i]
    env, row = geom.reset(s, (op,), folder, None)
    try:
        return env, check(i, dict(row, marks=landmarks(env, row)))
    except BaseException:
        env.close()
        raise


def measure(folder):
    stack(folder)
    rows = []
    for i in range(len(roster())):
        slot = folder/str(i)
        slot.mkdir()
        env, row = reset(i, slot)
        env.close()
        save(slot/'reset.json', row)
        rows.append(row)
        print(i, row['state']['request_id'], sha(encode(row)), flush=True)
    pin = verify(rows)
    save(folder/'resets.json', rows)
    return pin


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measure', type=Path)
    args = parser.parse_args()
    print(measure(args.measure.resolve()) if args.measure else verify(read(HERE/'resets.json')))
