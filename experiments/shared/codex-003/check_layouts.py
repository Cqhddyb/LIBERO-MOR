"""Phase 3.1: paired LIBERO initialization checks. No renderer or policy."""
import argparse
import csv
from collections import Counter, defaultdict
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import sys

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LIB = ROOT / "libero/libero"
MANIFEST = HERE.parent / "codex-002/pending_quartets.csv"
sys.path[:0] = [str(ROOT), str(HERE.parent / "gemini-001")]
from audit_confounds import load_pruned_init_stdlib, parse_bddl_sections, parse_regions
from libero.libero.envs.env_wrapper import ControlEnv


def digest(data):
    return sha256(data).hexdigest()


def state_hash(state):
    return digest(np.asarray(state, dtype="<f8").tobytes())


def load_groups():
    grouped = defaultdict(dict)
    with MANIFEST.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            key = row["source_task"], int(row["init_index"])
            assert row["cell"] not in grouped[key]
            grouped[key][row["cell"]] = row
    assert len(grouped) == 100 and len({task for task, _ in grouped}) == 10
    for (task, idx), cells in grouped.items():
        assert 0 <= idx < 10 and set(cells) == {f"{layout}_{tag}" for layout in ("original", "swapped") for tag in "AB"}
        ref = cells["original_A"]
        for key, row in cells.items():
            assert all(row[k] == ref[k] for k in ("A", "B", "init_archive_sha256"))
            assert row["target"] == row[key[-1]] and row["goal"] == f"(In {row['target']} basket_1_contain_region)"
            assert row["target_slot"] == cells["original_A" if key in ("original_A", "swapped_B") else "original_B"]["target_slot"]
    return grouped


def make_env(task):
    path = LIB / "bddl_files/libero_object" / (task + ".bddl")
    return ControlEnv(bddl_file_name=str(path), use_camera_obs=False, has_renderer=False,
                      has_offscreen_renderer=False, hard_reset=False, control_freq=20,
                      benchmark_distractor_pool=0, image_degradation="none")


def target_addresses(model, names):
    joints = [model.joint(name + "_joint0").id for name in names]
    assert len(set(joints)) == 2
    ids = [model.body(name + "_main").id for name in names]
    for j, body in zip(joints, ids):
        assert model.jnt_type[j] == mujoco.mjtJoint.mjJNT_FREE and model.jnt_bodyid[j] == body
    return np.asarray(model.jnt_qposadr[joints], dtype=int), ids


def read_source(task, row):
    blob = (LIB / "init_files/libero_object" / (task + ".pruned_init")).read_bytes()
    assert digest(blob) == row["init_archive_sha256"]
    shape, states, bad = load_pruned_init_stdlib(blob)
    assert not bad and shape == (50, 110)
    source = (LIB / "bddl_files/libero_object" / (task + ".bddl")).read_text(encoding="utf-8")
    regions = parse_regions(parse_bddl_sections(source)[":regions"], {"floor"})
    boxes = np.asarray([regions["floor_target_object_region"], regions["floor_other_object_region_0"]])
    assert f"(On {row['A']} floor_target_object_region)" in source
    assert f"(On {row['B']} floor_other_object_region_0)" in source
    return np.asarray(states), boxes


def check_layout(env, row, state, boxes, swapped):
    sim = env.env.sim
    model, data = sim.model._model, sim.data._data
    names = row["A"], row["B"]
    off, ids = target_addresses(model, names)
    assert state.size == 1 + model.nq + model.nv
    xy = 1 + off[:, None] + np.arange(2)
    # Check slot identity before the intervention. The two source boxes have a 15 cm gap.
    midpoint = (boxes[:, :2] + boxes[:, 2:]) / 2
    if np.any(np.linalg.norm(state[xy] - midpoint, axis=1) >= 0.075):
        raise ValueError(f"Unexpected source slots {state[xy]} vs {midpoint}")
    expected = state.copy()
    if swapped:
        expected[xy] = state[xy[::-1]]
    env.seed(int(row["init_index"]))
    env.reset()
    env.set_init_state(expected.copy())
    actual = env.get_sim_state()
    np.testing.assert_array_equal(actual, expected)
    base = data.xpos[ids].copy()
    np.testing.assert_allclose(base[:, :2], expected[xy], atol=1e-10, rtol=0)
    contacts, goals = set(), set()
    peaks = np.zeros(2)
    peak_xy = np.zeros(2)
    for step in range(11):
        if step:
            env.step(np.array([0., 0., 0., 0., 0., 0., -1.]))
            sim.forward()
        if not np.isfinite(env.get_sim_state()).all() or np.any(data.warning.number):
            raise RuntimeError(f"MuJoCo warning or invalid state at control step {step}")
        if abs(data.time - state[0] - step / 20) > 1e-7:
            raise RuntimeError("Unexpected elapsed time")
        peaks = np.maximum(peaks, np.linalg.norm(data.xpos[ids] - base, axis=1))
        peak_xy = np.maximum(peak_xy, np.linalg.norm(data.xpos[ids, :2] - base[:, :2], axis=1))
        for name in names:
            if env.env._eval_predicate(["in", name, "basket_1_contain_region"]):
                goals.add(name)
        for hit in data.contact:
            x, y = (int(model.geom_bodyid[g]) for g in hit.geom)
            for target, other in ((x, y), (y, x)):
                # Fixed world and floor geoms are normal supports. Test all other moving bodies.
                if target in ids and other != target and (model.body_weldid[other] or model.body(other).name.startswith(('robot', 'gripper', 'mount'))):
                    contacts.add('/'.join(sorted((model.body(target).name, model.body(other).name))))
    flags = [k for k, flag in (("contact", contacts), ("goal", goals), ("drift", peaks.max() > 0.010)) if flag]
    return dict(source_task=row['source_task'], init_index=row['init_index'], layout='swapped' if swapped else 'original',
                A=names[0], B=names[1], source_hash=state_hash(state), layout_hash=state_hash(actual),
                max_A_mm=round(float(peaks[0])*1000, 6), max_B_mm=round(float(peaks[1])*1000, 6),
                peak_xy_mm=round(float(peak_xy.max())*1000, 6),
                dz_A_mm=round(float(data.xpos[ids[0], 2]-base[0,2])*1000,6),
                dz_B_mm=round(float(data.xpos[ids[1], 2]-base[1,2])*1000,6),
                contacts='|'.join(sorted(contacts)), goals='|'.join(sorted(goals)), verdict='|'.join(flags) or 'pass')


def run(smoke=False):
    groups = load_groups()
    out, pairs, assets = [], Counter(), {}
    for task in sorted({t for t, _ in groups}):
        states, boxes = read_source(task, groups[task, 0]['original_A'])
        env = make_env(task)
        try:
            for idx in range(1 if smoke else 10):
                print(task, idx, flush=True)
                row = groups[task, idx]['original_A']
                for name in (row['A'], row['B']):
                    typ = name.removesuffix('_1')
                    xml = f'stable_hope_objects/{typ}/{typ}.xml'
                    assets[xml] = digest((LIB / 'assets' / xml).read_bytes())
                pair = [check_layout(env, row, states[idx], boxes, swap) for swap in (False, True)]
                assert pair[0]['layout_hash'] != pair[1]['layout_hash']
                passed = tuple(item['verdict'] == 'pass' for item in pair)
                pairs[{(True,True):'both_pass', (True,False):'swap_only_failed', (False,True):'original_only_failed', (False,False):'both_failed'}[passed]] += 1
                out.extend(pair)
        finally:
            env.close()
        if smoke:
            print(out)
            return
    assert len(out) == 200 and sum(pairs.values()) == 100
    for xml in ('scenes/libero_floor_base_style.xml', 'stable_scanned_objects/basket/basket.xml'):
        assets[xml] = digest((LIB / 'assets' / xml).read_bytes())
    report = {'scope':'headless placement and settling, sampled at 20 Hz', 'python':platform.python_version(),
              'packages':{p:version(p) for p in ('numpy','mujoco','robosuite','bddl','numba','scipy')},
              'manifest_sha256_lf':digest(MANIFEST.read_bytes().replace(b'\r\n',b'\n')), 'pairs':pairs, 'layouts':{}, 'xml_sha256':assets}
    for layout in ('original','swapped'):
        subset = [item for item in out if item['layout'] == layout]
        report['layouts'][layout] = dict(n=len(subset), verdicts=Counter(r['verdict'] for r in subset),
            max_drift_mm=max(max(r['max_A_mm'], r['max_B_mm']) for r in subset))
    with (HERE/'layouts.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(out[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(out)
    (HERE/'summary.json').write_text(json.dumps(report, indent=2, sort_keys=True)+'\n', encoding='utf-8', newline='\n')
    print(report['pairs'],report['layouts'])


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Assertions must be enabled')
    parser = argparse.ArgumentParser()
    parser.add_argument('--smoke', action='store_true')
    run(parser.parse_args().smoke)
