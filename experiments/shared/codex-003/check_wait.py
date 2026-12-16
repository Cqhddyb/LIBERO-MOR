"""Check the official ten-step wait and the following ten idle actions separately."""
import csv
import json
from collections import Counter

import numpy as np

from check_layouts import HERE, load_groups, make_env, read_source, state_hash, target_addresses


def observe(env, row, source, boxes, swapped):
    sim = env.sim
    m, d = sim.model._model, sim.data._data
    names = (row['A'], row['B'])
    off, ids = target_addresses(m, names)
    dofs = [int(m.jnt_dofadr[m.joint(n + '_joint0').id]) + 2 for n in names]
    xy = 1 + off[:, None] + np.arange(2)
    midpoint = (boxes[:, :2] + boxes[:, 2:]) / 2
    assert not np.any(np.linalg.norm(source[xy] - midpoint, axis=1) >= 0.075)
    state = source.copy()
    if swapped:
        state[xy] = source[xy[::-1]]
    env.seed(int(row['init_index']))
    env.reset()
    env.set_wait_phase(True)
    action = np.zeros(7, dtype=np.float32)
    action[-1] = -1
    obs = env.set_init_state(state)
    np.testing.assert_array_equal(state, env.get_sim_state())
    floor = m.geom('floor').id
    height = d.geom_xpos[floor, 2]
    positions, vz, flags, initial_contacts = [], [], [], []
    for t in range(21):
        if t:
            obs, _, done, _ = env.step(action.copy())
            if done:
                raise RuntimeError(f'unexpected early termination at step {t}')
        if t == 10:
            env.set_wait_phase(False)
            env.on_wait_complete(obs)
            handover = state_hash(env.get_sim_state())
        # Recompute derived geometry at the sampled control boundary.
        sim.forward()
        assert np.isfinite(env.get_sim_state()).all() and not np.any(d.warning.number)
        assert abs(d.time - state[0] - t / 20) < 1e-7
        positions.append(d.xpos[ids].copy())
        vz.append(d.qvel[dofs].copy())
        events = set()
        if any(env.env._eval_predicate(['in', n, 'basket_1_contain_region']) for n in names):
            events.add('goal')
        for contact in d.contact:
            g, h = map(int, contact.geom)
            for u, v in ((g, h), (h, g)):
                x, y = m.geom_bodyid[u], m.geom_bodyid[v]
                if x not in ids or x == y:
                    continue
                if v == floor:
                    if t == 0:
                        initial_contacts.append(contact.dist)
                elif m.body_weldid[y] or m.body(y).name.startswith(('robot', 'gripper', 'mount')):
                    events.add('contact')
        flags.append(events)
    pos, vel = np.asarray(positions), np.asarray(vz)
    record = dict(task=row['source_task'], index=row['init_index'], layout='swapped' if swapped else 'original',
                  source_hash=state_hash(source), layout_hash=state_hash(state), handover_hash=handover,
                  floor_mm=height*1000, initial_min_floor_contact_mm=min(initial_contacts)*1000 if initial_contacts else '',
                  initial_A_z_mm=pos[0,0,2]*1000, initial_B_z_mm=pos[0,1,2]*1000,
                  initial_A_vz_mps=vel[0,0], initial_B_vz_mps=vel[0,1], max_vz_mps=vel.max(),
                  wait_A_vz_mps=vel[10,0], wait_B_vz_mps=vel[10,1], end_abs_vz_mps=np.abs(vel[-1]).max())
    for start, label in ((0,'wait'), (10,'post')):
        delta = pos[start:start+11] - pos[start]
        peak = np.linalg.norm(delta, axis=2).max()
        record[label+'_drift_mm'] = peak*1000
        record[label+'_xy_mm'] = np.linalg.norm(delta[:,:,:2], axis=2).max()*1000
        problems = set.union(*flags[start:start+11])
        if peak > 0.010:
            problems.add('drift')
        record[label+'_status'] = '|'.join(sorted(problems)) or 'pass'
    return record, pos - pos[0]


def main():
    groups = load_groups()
    with (HERE/'layouts.csv').open(encoding='utf-8') as f:
        prior = {(r['source_task'], int(r['init_index']), r['layout']): r for r in csv.DictReader(f)}
    out, pairs = [], Counter()
    for task in sorted({k[0] for k in groups}):
        print(task, flush=True)
        states, boxes = read_source(task, groups[task,0]['original_A'])
        env = make_env(task)
        try:
            for i in range(10):
                row = groups[task,i]['original_A']
                (a, p), (b, q) = [observe(env,row,states[i],boxes,s) for s in (False,True)]
                for result in (a,b):
                    ref = prior[task,i,result['layout']]
                    assert all(result[k] == ref[k] for k in ('source_hash','layout_hash'))
                    result['paired_motion_delta_mm'] = np.linalg.norm(p-q,axis=2).max()*1000
                    out.append({k:round(float(v),9) if isinstance(v,np.floating) else v for k,v in result.items()})
                pairs['original_' + a['post_status'] + '__swapped_' + b['post_status']] += 1
        finally:
            env.close()
    assert len(out) == 200 and sum(pairs.values()) == 100
    result = {'n':len(out),'post_wait_pairs':pairs,
              'initial_floor_contact_count':sum(r['initial_min_floor_contact_mm'] != '' for r in out)}
    for layout in ('original','swapped'):
        subset = [r for r in out if r['layout'] == layout]
        stats = {k:Counter(r[k] for r in subset) for k in ('wait_status','post_status')}
        for k in out[0]:
            if k.endswith(('_mm','_mps')):
                values = [r[k] for r in subset if r[k] != '']
                if values:
                    stats[k] = [min(values),max(values)]
        result[layout] = stats
    with (HERE/'wait_layouts.csv').open('w',newline='',encoding='utf-8') as f:
        writer = csv.DictWriter(f,fieldnames=out[0],lineterminator='\n')
        writer.writeheader()
        writer.writerows(out)
    text = json.dumps(result,indent=2,sort_keys=True)+'\n'
    (HERE/'wait_summary.json').write_text(text,encoding='utf-8',newline='\n')
    print(text)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Use normal Python mode with assertions enabled')
    main()
