"""Position-only scene replay and joint-limited approach feasibility checks."""
import csv
import json
from collections import Counter

import mujoco
import numpy as np
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

from check_layouts import HERE, load_groups, make_env, read_source, state_hash, target_addresses


def restore(env, ref, row, source):
    m = env.sim.model._model
    off, ids = target_addresses(m, (row['A'], row['B']))
    xy = 1 + off[:, None] + np.arange(2)
    state = source.copy()
    if ref['layout'] == 'swapped':
        state[xy] = source[xy[::-1]]
    assert state_hash(state) == ref['layout_hash'] and state_hash(source) == ref['source_hash']
    env.seed(int(row['init_index']))
    env.reset()
    env.set_wait_phase(True)
    env.set_init_state(state)
    action = np.array([0., 0., 0., 0., 0., 0., -1.], dtype=np.float32)
    for step in range(1, 11):
        obs, _, done, _ = env.step(action.copy())
        assert not done
        if step == 10:
            env.set_wait_phase(False)
            env.on_wait_complete(obs)
        env.sim.forward()
    if state_hash(env.get_sim_state()) != ref['handover_hash']:
        raise ValueError('Handover mismatch: ' + row['source_task'] + ' ' + row['cell'])
    return ids


def approach(env, target_body):
    m, live = env.sim.model._model, env.sim.data._data
    data = mujoco.MjData(m)
    data.qpos[:] = live.qpos
    robot = env.env.robots[0]
    site = int(robot.eef_site_id)
    qidx = robot._ref_joint_pos_indexes
    limits = m.jnt_range[robot._ref_joint_indexes]
    assert len(qidx) == 7 and np.all(m.jnt_limited[robot._ref_joint_indexes])
    start = data.qpos[qidx].copy()
    goal = live.xpos[target_body] + [0., 0., 0.120]
    desired = Rotation.from_matrix(live.site_xmat[site].reshape(3, 3)).inv()

    def residual(q):
        data.qpos[qidx] = q
        mujoco.mj_fwdPosition(m, data)
        current = Rotation.from_matrix(data.site_xmat[site].reshape(3, 3))
        return np.r_[data.site_xpos[site] - goal, 0.1 * (current * desired).as_rotvec()]

    sol = least_squares(residual, start, bounds=tuple(limits.T), max_nfev=100)
    error = residual(sol.x)
    assert np.isfinite(error).all()
    mm = float(np.linalg.norm(error[:3])*1000)
    deg = float(np.rad2deg(np.linalg.norm(error[3:])/0.1))
    names = [m.body(i).name for i in range(m.nbody)]
    arm = {i for i, name in enumerate(names) if name.startswith(('robot', 'gripper', 'mount'))}
    new = set()
    for k, q in enumerate(np.linspace(start, sol.x, 31)):
        data.qpos[qidx] = q
        mujoco.mj_fwdPosition(m, data)
        pairs = {tuple(sorted(map(int, c.geom))) for c in data.contact
                 if any(m.geom_bodyid[g] in arm for g in c.geom)}
        if k == 0:
            initial = pairs
        new.update(pairs - initial)
    bodies = sorted({'/'.join(sorted(names[m.geom_bodyid[g]] for g in p)) for p in new})
    flags = [name for name, flag in [('solver', not sol.success), ('position', mm > 5),
                                    ('rotation', deg > 5), ('contact', bool(new))] if flag]
    return dict(position_mm=round(mm, 8), rotation_deg=round(deg, 8), evaluations=sol.nfev,
                contacts='|'.join(bodies), verdict='|'.join(flags) or 'pass')


def main():
    groups = load_groups()
    with (HERE/'wait_layouts.csv').open(encoding='utf-8') as f:
        refs = {(r['task'], int(r['index']), r['layout']): r for r in csv.DictReader(f)}
    assert len(refs) == 200
    rows = []
    group_counts = Counter()
    for task in sorted({key[0] for key in groups}):
        print(task, flush=True)
        states, _ = read_source(task, groups[task,0]['original_A'])
        env = make_env(task)
        try:
            for idx in range(10):
                cells = groups[task,idx]
                for layout in ('original','swapped'):
                    ref = refs[task,idx,layout]
                    ids = restore(env,ref,cells[layout+'_A'],states[idx])
                    for tag, body in zip('AB',ids):
                        cell = layout+'_'+tag
                        result = approach(env,body)
                        rows.append(dict(source_task=task,init_index=idx,cell=cell,target=cells[cell]['target'],
                                         handover_hash=ref['handover_hash'], **result))
                    assert state_hash(env.get_sim_state()) == ref['handover_hash']
                group_counts[sum(r['verdict']=='pass' for r in rows[-4:])] += 1
        finally:
            env.close()
    assert len(rows) == 400 and sum(group_counts.values()) == 100
    report = {'positions':len(rows),'quartets_by_number_passing':group_counts,
              'verdicts':Counter(r['verdict'] for r in rows),
              'by_cell':{c:Counter(r['verdict'] for r in rows if r['cell']==c) for c in sorted(cells)},
              'max_position_mm':max(r['position_mm'] for r in rows),
              'max_rotation_deg':max(r['rotation_deg'] for r in rows)}
    with (HERE/'approaches.csv').open('w',encoding='utf-8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    text = json.dumps(report,indent=2,sort_keys=True)+'\n'
    (HERE/'approach_summary.json').write_text(text,encoding='utf-8',newline='\n')
    print(text)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Use normal Python mode with assertions enabled')
    main()
