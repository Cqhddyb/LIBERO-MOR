"""Policy-independent Atlas handovers: measure before dispatch, verify before every use.

Only give the policy its permitted observations. The scene, handover and segmentation
receipts are evaluator-only. These checks admit a start, not a policy score.
"""
from __future__ import annotations

from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'experiments/shared/codex-031-atlas'))
from bank_audit import bank, need, sha
import linux_camera as camera
from verify_reset import check_fields


def cpu_reasons(scene, i, cpu):
    state, geometry = cpu
    check_fields([dict(start_id=scene.start(i)['start_id'], branches=[state, state])])
    return camera.flags(geometry, (scene.id, i, state['trace'], state['end'], camera.passed(state)))


def reasons(scene, i, proof):
    need(set(proof) == {'start_id', 'cpu', 'gpu'} and proof['start_id'] == scene.start(i)['start_id'],
         'handover assigned to another start')
    return (cpu_reasons(scene, i, proof['cpu']) +
            camera.gpu_check(proof['cpu'][0], proof['gpu']))


def task_file(scene, i, goal, folder, *, existing=False):
    meta, text = scene.compile(i, goal)
    path = folder / 'episode.bddl'
    if not existing:
        with path.open('xb') as stream:
            stream.write(text.encode())
    need(path.read_bytes() == text.encode(), 'task file changed')
    return path, meta['seed']


def paired_goals(goals):
    need(goals in (camera.GOALS, ('ap-br','ar-bp')), 'unknown handover pair')
    return goals


def measure_cpu(scene, i, folder, *, goals=camera.GOALS):
    # Different placements must have the *same* reset trajectory. Measure the
    # second one geometrically rather than inferring visibility from the first.
    result = []
    for goal in paired_goals(goals):
        branch = folder / goal
        branch.mkdir(parents=True)
        path, seed = task_file(scene, i, goal, branch)
        env = camera.engine(path, seed)
        try:
            if not result:
                result.append(camera.observe(env, scene, seed))
            else:
                state = result[0]
                geom = camera.geometry(env, scene, i, state['trace'], state['end'])
                result.append(dict(start_id=scene.start(i)['start_id'], trace=state['trace'], end=state['end'], **geom))
        finally:
            env.close()
    return result


def pictures(env):
    images = {}
    for view in camera.VIEWS:
        rgb = env.sim.render(width=256, height=256, camera_name=view)
        need(rgb.shape == (256, 256, 3) and rgb.dtype == np.uint8 and np.std(rgb) > 1, 'invalid RGB')
        images[view] = sha(rgb.tobytes())
    return images


def measure_gpu(scene, i, folder, egl, *, goals=camera.GOALS):
    result = []
    for goal in paired_goals(goals):
        branch = folder / goal
        branch.mkdir(parents=True)
        path, seed = task_file(scene, i, goal, branch)
        camera.seed(seed)
        env = camera.make_deterministic_env(str(path), gpu_id=egl)
        try:
            state = camera.observe(env, scene, seed)
            result.append(dict(trace=state['trace'], end=state['end'], passed=bool(camera.passed(state)),
                               rgb=pictures(env), pixels=camera.camera_counts(env, scene),
                               samples=int(env.sim.model._model.vis.quality.offsamples)))
        finally:
            env.close()
    return result


def handover(trial, folder, egl, proof):
    """Validate the actual reset. `egl=None` is reserved for action-only CPU replay."""
    scene = bank.SCENES[trial.scene_id]
    need(not reasons(scene, trial.init, proof), 'inadmissible start')
    path, seed = task_file(scene, trial.init, trial.goal, folder, existing=egl is None)
    camera.seed(seed)
    env = camera.make_deterministic_env(str(path), use_camera=egl is not None,
                                        gpu_id=egl if egl is not None else 0)
    try:
        state = camera.observe(env, scene, seed)
        need(camera.passed(state) and all(state[k] == proof['cpu'][0][k] for k in ('trace', 'end')),
             'actual handover disagrees with CPU')
        if egl is not None:
            need(pictures(env) == proof['gpu'][0]['rgb'] and env.sim.model._model.vis.quality.offsamples == 0,
                 'actual camera mismatch')
        return env
    except BaseException:
        env.close()
        raise
