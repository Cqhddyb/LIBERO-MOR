"""Development-only checks. Replay paired labels, or intervene on gripper actions alone."""
import argparse
from pathlib import Path

from audit import HERE, handover, load_groups, make_env, read_source, refs, state_hash, views
from oracle import HORIZON, rollout
from verify import key, read, write


class OpenFrom:
    def __init__(self, env, first):
        self.env = env.env
        self.sim = env.sim
        self.get_sim_state = env.get_sim_state
        self.raw = env
        self.first = first
        self.t = 0

    def step(self, action):
        self.t += 1
        if self.t >= self.first:
            action = action.copy()
            action[-1] = -1.
        return self.raw.step(action)


def controls(task_id, output):
    pilot = {key(r): r for r in read(HERE / 'pilot.csv')}
    task = sorted({t for t, _, _ in pilot})[task_id]
    ref = refs()
    cells = load_groups()[task, 0]
    state = read_source(task, cells['original_A'])[0][0]
    rows = []
    output.mkdir(parents=True, exist_ok=True)
    env = make_env(task)
    try:
        for cell, row in cells.items():
            p = pilot[task, 0, cell]
            opposite = cell[:-1] + ('A' if cell.endswith('B') else 'B')
            q = pilot[task, 0, opposite]
            assert p['handover_hash'] == q['handover_hash']
            for branch, first in [('normal', None), ('opposite', None), ('open', 1), ('early', 111)]:
                if first is not None:
                    ids = handover(env, ref[task, 0, cell.split('_')[0]], row, state)
                    assert state_hash(env.get_sim_state()) == p['handover_hash']
                    snapshot = None
                    if task_id == 0 and cell == 'original_A':
                        views(env)
                        env.sim._render_context_offscreen.vopt.geomgroup[:2] = [0, 1]
                        snapshot = output / (branch + '.png')
                    wrapper = OpenFrom(env, first)
                    observed = rollout(wrapper, row, ids, snapshot=snapshot)
                    assert wrapper.t == HORIZON
                else:
                    observed = p if branch == 'normal' else q
                requested, other = observed['first_in'], observed['first_other_in']
                if branch == 'opposite':
                    requested, other = other, requested
                # Height and contact fields always refer to the object commanded to the controller.
                rows.append(dict(source_task=task, init_index=0, cell=cell, request=p['target'],
                                 commanded=q['target'] if branch == 'opposite' else p['target'],
                                 branch=branch, rerun=int(first is not None),
                                 first_grasp=observed['first_grasp'],
                                 commanded_held=observed['held'], commanded_lifted=observed['lifted'],
                                 commanded_carried=observed['carried'], commanded_peak_mm=observed['peak_mm'],
                                 requested_in=requested, other_in=other, source_done=observed['source_done'],
                                 commanded_status=observed['status']))
    finally:
        env.close()
    write(output / f'{task_id}.csv', rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('task_id', type=int, choices=range(3))
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    controls(args.task_id, args.output)
