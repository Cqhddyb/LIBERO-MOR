"""Apply pre-registered perturbations through the action interface."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-004'))
from audit import handover, load_groups, make_env, read_source, refs, state_hash
from controls import OpenFrom
from oracle import HORIZON, rollout
from verify import key, read, write


class Fault(OpenFrom):
    def __init__(self, env, kind):
        self.kind = kind
        first = {'open': 1, 'height': HORIZON + 1, 'both': 1, 'loss_after_lift': 111}
        super().__init__(env, first[kind])
        self.clipped = self.opened = 0

    def step(self, action):
        action = action.copy()
        if self.kind in ('height', 'both') and 37 <= self.t + 1 <= 79 and action[2] < 0:
            action[2] = 0.
            self.clipped += 1
        if self.t + 1 >= self.first and action[-1] > 0:
            self.opened += 1
        return super().step(action)


def run(task_id, kind, out):
    index = {key(r): r for r in read(HERE.parent / 'codex-004/physical_v1.csv')
             if r['split'] == 'diagnostic' and r['init_index'] == '0'}
    task = sorted({k[0] for k in index})[task_id]
    cells = load_groups()[task, 0]
    state = read_source(task, cells['original_A'])[0][0]
    env = make_env(task)
    rows = []
    try:
        for cell, row in cells.items():
            ref = refs()[task, 0, cell.split('_')[0]]
            ids = handover(env, ref, row, state)
            record = index[task, 0, cell]
            assert record['physics'] == 'witnessed' and state_hash(env.get_sim_state()) == record['handover_hash']
            wrapper = Fault(env, kind)
            result = rollout(wrapper, row, ids)
            assert wrapper.t == HORIZON
            rows.append(dict(source_task=task, init_index=0, cell=cell, kind=kind,
                             handover_hash=record['handover_hash'], z_edits=wrapper.clipped,
                             grip_edits=wrapper.opened, **result))
    finally:
        env.close()
    write(out / f'{task_id}-{kind}.csv', rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('task_id', type=int, choices=range(4))
    p.add_argument('kind', choices=('open', 'height', 'both', 'loss_after_lift'))
    p.add_argument('out', type=Path)
    args = p.parse_args()
    run(args.task_id, args.kind, args.out)
