"""Run the frozen paired evaluation with an evaluator-only, read-only physics observer."""
import argparse
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-006'))
import evaluate as ev
from oft import OFT


class Observer:
    def start(self, env, row):
        m = env.sim.model._model
        self.d = env.sim.data._data
        self.hand = env.env.robots[0].eef_site_id
        self.basket = m.site('basket_1_contain_region').id
        self.names = (row['A'], row['B'])
        self.target = row['target']
        self.ids = [m.body(n + '_main').id for n in self.names]
        self.z = self.d.xpos[self.ids, 2].copy()
        self.runs = []

    def record(self, mask, stable, now):
        # Two 7-bit object event fields, plus noncandidate grasp and any finger contact.
        bits = (int(any(n not in self.names for n in stable)) << 14) | (int(bool(mask)) << 15)
        for j, name in enumerate(self.names):
            xyz = self.d.xpos[self.ids[j]]
            near = np.linalg.norm(xyz - self.d.site_xpos[self.hand]) <= .100
            held = name in stable
            lift = held and xyz[2] - self.z[j] >= .050
            carry = lift and np.linalg.norm(xyz[:2] - self.d.site_xpos[self.basket, :2]) <= .050
            inside = now[int(name != self.target)]
            flags = near, name in mask, held, lift, carry, inside, inside and not mask
            bits |= sum(int(v) << (7*j+i) for i, v in enumerate(flags))
        if self.runs and self.runs[-1][1] == bits:
            self.runs[-1][0] += 1
        else:
            self.runs.append([1, bits])


def run_group(policy, name, task_id, idx, out, trusted):
    table = ev.read(ev.BASE / 'physical_v1.csv')
    task = sorted({r['source_task'] for r in table})[task_id]
    cells = [r for r in table if ev.key(r)[:2] == (task, idx)]
    assert len(cells) == 4 and all(r['physics'] == 'witnessed' and r['split'] in ('dev', 'diagnostic') for r in cells)
    seed = 60100 + 100 * task_id + idx
    states, _ = ev.read_source(task, cells[0])
    refs = ev.refs()
    env = ev.ControlEnv(bddl_file_name=str(ev.LIB / 'bddl_files/libero_object' / (task + '.bddl')),
                        use_camera_obs=True, has_renderer=False, has_offscreen_renderer=True,
                        hard_reset=False, control_freq=20, camera_names=list(ev.CAMERAS),
                        camera_heights=256, camera_widths=256, benchmark_distractor_pool=0,
                        image_degradation='none')
    rows, actions, matched = [], {}, {}
    try:
        for row in cells:
            cell = row['cell']
            layout = cell.split('_')[0]
            observer = Observer()
            r, act = ev.run_episode(name, policy, env, row, refs[task, idx, layout], states, seed, trusted, observer)
            assert np.abs(act).max() <= 1.000001
            assert r['block'] == (10 if name == 'smol' else 8)
            inputs = r['input_hashes'], r['handover_hash'], r['seed'], r['task_key']
            assert inputs == matched.setdefault(layout, inputs)
            r['runs'] = observer.runs
            actions[cell] = act
            rows.append(r)
            print(name, task_id, idx, cell, r['first_grasp'], r['stable'], flush=True)
    finally:
        env.close()
    filename = f'{name}-{task_id}-{idx}'
    np.savez_compressed(out / (filename + '.npz'), **actions)
    info = policy.info if name == 'oft' else {'weight_sha256': ev.WEIGHTS[name][1]}
    record = dict(gpu=ev.torch.cuda.get_device_name(), device=int(os.environ['CUDA_VISIBLE_DEVICES']),
                  policy=info, rows=rows)
    with (out / (filename + '.json')).open('x', encoding='utf-8') as f:
        json.dump(record, f, separators=(',', ':'), allow_nan=False)
        f.write('\n')


def main():
    p = argparse.ArgumentParser()
    p.add_argument('model', choices=['intact', 'smol', 'oft'])
    p.add_argument('out', type=Path)
    p.add_argument('reference', type=Path)
    p.add_argument('groups', nargs='+', help='task:index pairs')
    args = p.parse_args()
    gpu = os.environ['CUDA_VISIBLE_DEVICES']
    assert gpu == os.environ['MUJOCO_EGL_DEVICE_ID'] and gpu.isdigit()
    assert ev.torch.cuda.device_count() == 1 and ev.torch.cuda.get_device_name().endswith('RTX 5090')
    groups = [tuple(map(int, pair.split(':'))) for pair in args.groups]
    assert all(0 <= t <= 6 and 0 <= i <= 9 for t, i in groups)
    args.out.mkdir(parents=True, exist_ok=True)
    policy = OFT() if args.model == 'oft' else ev.load_policy(args.model)
    print('Loaded', args.model, gpu, flush=True)
    try:
        with np.load(args.reference, allow_pickle=False) as trusted:
            for task, idx in groups:
                if not (args.out / f'{args.model}-{task}-{idx}.json').exists():
                    run_group(policy, args.model, task, idx, args.out, trusted)
    finally:
        policy.close()


if __name__ == '__main__':
    main()
