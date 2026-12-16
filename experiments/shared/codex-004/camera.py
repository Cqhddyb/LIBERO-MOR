"""Compare two manual render modes with a standard camera-enabled ControlEnv."""
import csv
import json
from pathlib import Path
import sys

import numpy as np

from audit import (CAMERAS, HERE, LIB, handover, load_groups, make_env, read_source,
                   refs, state_hash, views)
from check_layouts import ControlEnv
from oracle import rollout


def main(snapshot):
    groups = load_groups()
    task = sorted({t for t, _ in groups})[0]
    row = groups[task, 0]['original_A']
    ref = refs()[task, 0, 'original']
    state = read_source(task, row)[0][0]
    with (HERE / 'pilot.csv').open(encoding='utf-8') as f:
        pilot = next(csv.DictReader(f))
    assert (task, '0', 'original_A') == tuple(pilot[k] for k in ('source_task', 'init_index', 'cell'))
    env = make_env(task)
    try:
        ids = handover(env, ref, row, state)
        assert state_hash(env.get_sim_state()) == pilot['handover_hash']
        gpu, default = views(env)
        opt = env.sim._render_context_offscreen.vopt
        before = opt.geomgroup.tolist()
        opt.geomgroup[:2] = [0, 1]
        after = opt.geomgroup.tolist()
        _, corrected = views(env)
        observed = rollout(env, row, ids, snapshot=snapshot)
        assert all(pilot[k] == ('' if v is None else str(v)) for k, v in observed.items())
    finally:
        env.close()
    path = LIB / 'bddl_files/libero_object' / (task + '.bddl')
    env = ControlEnv(bddl_file_name=str(path), use_camera_obs=True, has_renderer=False,
                     has_offscreen_renderer=True, hard_reset=False, control_freq=20,
                     camera_names=list(CAMERAS), camera_heights=224, camera_widths=224,
                     benchmark_distractor_pool=0, image_degradation='none')
    try:
        handover(env, ref, row, state)
        assert state_hash(env.get_sim_state()) == pilot['handover_hash']
        _, standard = views(env)
        assert after == env.sim._render_context_offscreen.vopt.geomgroup.tolist()
    finally:
        env.close()
    summary = dict(renderer=gpu, before=before, after=after, replay_matches_pilot=True)
    for name in CAMERAS:
        summary[name] = {k: int(np.any(a != corrected[name], axis=2).sum()) for k, a in
                         [('changed_pixels', default[name]), ('different_from_standard', standard[name])]}
    print(summary)
    (HERE / 'camera.json').write_text(json.dumps(summary, indent=2) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main(Path(sys.argv[1]))
