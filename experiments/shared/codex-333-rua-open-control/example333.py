"""A deterministic interface fixture, not a robot, trained actor or task result."""
import argparse
from pathlib import Path
import sys
import tempfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'scripts'))
import vla_diag_rua_open_control as oc

TEXT = 'Move the mug to the basket.'


class LogicalClock:
    """Use invented nanoseconds to check bookkeeping and reproducibility only."""
    def __init__(self):
        self.t = 0

    def __call__(self):
        self.t += 1000
        return self.t


class Display:
    """A visible switch requests opposite roles every half-window; motion affects the wrist view."""
    def __init__(self):
        self.ticks = 0
        self.moved = False
        self.pictures = 0

    def observe(self):
        obs = dict(robot0_eef_pos=np.array([0., 0., 1.01]), robot0_eef_quat=np.array([0., 0., 0., 1.]),
                   robot0_gripper_qpos=np.array([.03, -.03]), evaluator_only='do not publish')
        if self.ticks < oc.TICKS and self.ticks % oc.CHUNK == 0:
            self.pictures += 1
            lit = (self.ticks // oc.CHUNK) % 4 in (0, 3)
            obs['agentview_image'] = np.full(oc.SHAPE, 255 * lit, dtype=np.uint8)
            obs['robot0_eye_in_hand_image'] = np.full(oc.SHAPE, 127 * self.moved, dtype=np.uint8)
        return obs

    def step(self, action):
        self.ticks += 1
        self.moved = bool(action[0] > 0)
        return self.observe()


def upper(packet):
    front, wrist, state = packet.arrays()
    block = np.zeros((10, 7), dtype=np.float32)
    block[:, 6] = -1.
    block[3:, 0] = .125 if wrist[0, 0, 0] else .25
    return packet.digest(), bool(front[0, 0, 0]), block


def skill(packet):
    block = np.zeros((10, 7), dtype=np.float32)
    block[:, 6] = -1.
    block[3:, 0] = -.125
    return packet.digest(), block


def registration(i=0):
    return oc.plan(i, oc.pin('synthetic-start'), TEXT, oc.pin('synthetic-upper'), oc.pin('synthetic-skill'))


def example(store, i=0, supervisor=upper, worker=skill):
    reg = registration(i)
    rows = []
    for arm in oc.order(i):
        world = Display()
        tape, receipt = oc.execute(store, reg, arm, TEXT, world.observe(), world.step, supervisor, worker,
                                   clock=LogicalClock())
        if world.ticks != oc.TICKS or world.pictures != 28 or tape.shape != (280, 7):
            raise RuntimeError('wrong synthetic delivery')
        rows.append(receipt)
    return dict(registration=reg, arms=rows)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path, help='new file for the synthetic receipt quartet')
    args = cli.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        doc = example(directory)
    plan, seal = oc.pin(doc['registration']), oc.pin(doc)
    card = oc.verify(doc, plan, seal)
    if args.out:
        with args.out.open('xb') as f:
            f.write(oc.encode(doc) + b'\n')
    print(oc.encode(dict(synthetic=True, plan=plan, seal=seal, score=card['score'],
                         grants={k: r['returned'] for k, r in card['arms'].items()},
                         contrast=card['comparisons']['hybrid__takeover'])).decode('ascii'))


if __name__ == '__main__':
    main()
