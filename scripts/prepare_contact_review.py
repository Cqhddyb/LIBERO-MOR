"""Private, offline reviewer-material export. No policy queries or image rendering."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

import numpy as np

UIDS = {'spatial_00_between_plate_ramekin', 'object_03_chocolate_pudding',
        'object_04_cream_cheese', 'goal_03_put_bowl_on_plate', 'l10_07_two_mugs_left_right_plates'}
CLASSES = ('clean_normal', 'fixed_slot_preference', 'wrong_language_target_map',
           'exo_camera_corruption', 'wrist_camera_corruption', 'proprio_offset_sensitivity',
           'stale_queue_no_replan', 'premature_open_no_slip_recovery', 'decision_latency_stutter')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def select(cache, manifest):
    payload = json.loads(manifest.read_bytes())
    payload.pop('manifest_sha256')
    digest = sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    check(digest == 'dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84', 'manifest')
    allowed = {e['episode_id']: e for e in payload['episodes'] if e['task_uid'] in UIDS and
               e['init_index'] in (1, 2) and e['probe'] in ('s0', 'C1_spatial', 'C2_rebind')}
    groups = defaultdict(list)
    for init in (1, 2):
        for name in CLASSES:
            stem = f'blind__init{init}__{name}'
            doc = json.loads((cache/'subject_cache'/f'{stem}.json').read_bytes())
            check(doc['internal_id'] == stem and doc['split'] == 'blind_eval', 'subject')
            ids = set()
            for item in doc['spotcheck_candidates']:
                e = item['episode_spec']
                eid = e['episode_id']
                if eid not in allowed:
                    continue
                check(allowed[eid] == e and e['init_index'] == init and eid not in ids, 'identity')
                ids.add(eid)
                digest = sha256(f'review026:{stem}:{eid}'.encode()).hexdigest()
                groups[e['suite']].append((digest, stem, item))
            check(ids == {k for k, e in allowed.items() if e['init_index'] == init}, 'missing candidate')
    check(len(groups) == 4, 'suite')
    return sorted(row for items in groups.values() for row in sorted(items)[:10])


def extract(env, e, rec, arr, v):
    _, hand = v.reset_and_handover(env, arr['source_state'], seed=e['seed'], c1_mode=e['c1_mode'],
                                   c1_objects=e['c1_objects'], c1_shift_xy=rec.get('c1_shift_xy'),
                                   goal_predicates=e['goal_predicates'])
    check(hand == rec['handover_state_sha256'], 'second handover')
    m, d = env.sim.model._model, env.sim.data._data
    names = sorted(set(env.env.objects_dict) | set(env.env.fixtures_dict), key=lambda s: (-len(s), s))
    geom = env.env.robots[0].gripper.important_geoms
    fingers = {m.geom(g).id: bit for key, bit in [('left_finger', 1), ('right_finger', 2)] for g in geom[key]}
    body = {i: next((s for s in names if ((m.body(i).name or '') + '_').startswith(s + '_')), None)
            for i in range(m.nbody)}
    roots = {s: i for i, s in body.items() if s and m.body(i).name == s + '_main'}
    start = {s: float(d.xpos[i, 2]) for s, i in roots.items()}
    contact, height = defaultdict(list), defaultdict(list)
    first, lifted = None, None
    for t, act in enumerate(arr['executed_actions'], 1):
        env.step(act)
        env.sim.forward()
        mask = defaultdict(int)
        for c in d.contact[:d.ncon]:
            for a, b in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                s = body[int(m.geom_bodyid[b])]
                if a in fingers and s:
                    mask[s] |= fingers[a]
        for s in names:
            contact[s].append(mask[s])
            if s in roots:
                z = float(d.xpos[roots[s], 2]) - start[s]
                height[s].append(round(1000 * z, 1))
                if z >= 0.020 and lifted is None and s in (e['c1_objects'] or e['primary_targets']):
                    lifted = [s, t]
        stable = [s for s in names if contact[s][-3:] == [3, 3, 3]]
        if first is None and stable:
            first = [stable, t]
    pe = rec['probe_events']
    recorded = [pe['first_grasp_instance'], pe['first_grasp_step']]
    keep = sorted({s for s in names if any(contact[s])} | set(e['primary_targets']) | set(e['c1_objects']))
    tracks = {s: {'bits': ''.join(map(str, contact[s])), 'mm': height.get(s)} for s in keep}
    return tracks, dict(first=first, recorded=recorded, first_lift=lifted,
                        exact=([first[0][0], first[1]] == recorded and len(first[0]) == 1)
                        if first else recorded == [None, None])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('repo', 'cache', 'bddl', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    check(os.environ.get('CUDA_VISIBLE_DEVICES') == '', 'CPU only')
    core = args.repo/'experiments/shared/vla-diag-four-suite-core-probes'
    sys.path[:0] = [str(core), str(args.repo)]
    import auditable_verifier as v
    selected = select(args.cache, core/'manifest_vla_diag_core_v1.json')
    args.output.mkdir(parents=True, exist_ok=False)
    cases, key = {}, {}
    for i, (digest, stem, item) in enumerate(selected, 1):
        case = f'R{i:02d}'
        e, rec = item['episode_spec'], item['recorded_result']
        bddl = args.bddl/e['suite']/(e['task_name']+'.bddl')
        npz = args.cache/'spotcheck_npz'/f"spot_{stem}__{e['episode_id']}.npz"
        check(bddl == Path(item['bddl_path']) and npz == Path(item['npz_file']), 'cache identity')
        with np.load(npz, allow_pickle=False) as arr:
            check(v.array_sha256(arr['executed_actions']) == rec['executed_actions_sha256'], 'action digest')
            audit = v.verify_cpu_replay(str(bddl), e, arr['source_state'], arr['executed_actions'], rec)
            check(audit['passed'] and audit['terminal_state_exact'], case+': replay')
            env = v.make_deterministic_env(str(bddl), use_camera=False)
            try:
                cases[case], match = extract(env, e, rec, arr, v)
            finally:
                env.close()
        key[case] = dict(selection=digest, suite=e['suite'], **audit, **match)
        print(case, 'replay OK', flush=True)
    for fname, data in [('tracks', cases), ('key', key)]:
        (args.output/(fname+'.json')).write_text(json.dumps(data, sort_keys=True)+'\n', encoding='utf8')


if __name__ == '__main__':
    main()
