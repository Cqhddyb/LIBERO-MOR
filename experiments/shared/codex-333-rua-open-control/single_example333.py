"""Four synthetic permissions with a real control loop and no model or simulator."""
import argparse
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import example333 as fixture
from one_read333 import Image, Stamp, execute, oc, pin, verify


class Display:
    """Separate sensor and dynamics clocks. No implicit camera call in step()."""
    def __init__(self, episode):
        self.episode = episode
        self.ticks = 0
        self.moved = False
        self.reads = []
        self.actions = []

    def position(self):
        return Stamp(self.episode, self.ticks, pin([self.ticks, self.moved]))

    def proprio(self):
        return dict(robot0_eef_pos=np.array([0.,0.,1.01]), robot0_eef_quat=np.array([0.,0.,0.,1.]),
                    robot0_gripper_qpos=np.array([.03,-.03]))

    def capture(self):
        stamp = self.position()
        self.reads.append(stamp.tick)
        lit = (self.ticks//oc.CHUNK) % 4 in (0,3)
        return (Image('front', stamp, np.full(oc.SHAPE, 255*lit, dtype=np.uint8)),
                Image('wrist', stamp, np.full(oc.SHAPE, 127*self.moved, dtype=np.uint8)))

    def step(self, command):
        self.ticks += 1
        self.moved = bool(command[0] > 0)
        self.actions.append(command.tobytes())


def example(store, index=0):
    reg = fixture.registration(index)
    wires, records = [], []
    for arm in oc.order(index):
        # For a real reset, allocate an independent private episode id.
        identity = pin(['synthetic', index, arm])
        source = Display(identity)
        tape, wire, record = execute(store, reg, arm, fixture.TEXT, identity, source,
                                     fixture.upper, fixture.skill, clock=fixture.LogicalClock())
        if source.reads != list(range(0, 280, 10)) or b''.join(source.actions) != tape.tobytes():
            raise ValueError('wrong physical schedule')
        wires.append(wire)
        records.append(record)
    return dict(control=dict(registration=reg, arms=wires), records=records)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path)
    args = cli.parse_args()
    with TemporaryDirectory() as store:
        doc = example(store)
    plan, seal = pin(doc['control']['registration']), pin(doc)
    card = verify(doc, plan, seal)
    if args.out:
        with args.out.open('xb') as out:
            out.write(oc.encode(doc)+b'\n')
    print(oc.encode(dict(synthetic=True, plan=plan, seal=seal, score=None,
                         camera_pairs=sum(x['camera_pairs'] for x in card['arms'].values()),
                         deliveries=2*sum(x['packets_to_each'] for x in card['arms'].values()),
                         contrast=card['comparisons']['hybrid__takeover'])).decode('ascii'))
