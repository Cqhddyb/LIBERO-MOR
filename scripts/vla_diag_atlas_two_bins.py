"""Two-bin sorting. Compile a paired BDDL start without opening any existing task.

Here p refers to the wooden tray, r to the basket. Both are containment
regions. Only the instruction is a policy input. These files are not proofs
of feasibility or evidence of a held-out training distribution.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

if __package__:
    from . import vla_diag_atlas as base
else:
    import vla_diag_atlas as base

VERSION = 'atlas-two-bins-v1'
BRANCHES = ('ap-br', 'ar-bp')
TABLES = ('coffee_table', 'floor')
BINS = ('wooden_tray', 'basket')
XY = ((-191, -87), (-191, 87), (31, -205), (31, 205), (170, 0))


@dataclass(frozen=True)
class SortingScene(base.Scene):
    def __post_init__(self):
        if self.arena not in TABLES or base.TARGETS.index(self.a) >= base.TARGETS.index(self.b):
            raise ValueError('unregistered surface or object pair')

    @property
    def id(self):
        return '--'.join(('two-bins', self.arena, self.a, self.b))

    @property
    def objects(self):
        return self.a, self.b, *BINS, base.BYSTANDER

    def start(self, i):
        if type(i) is not int or i != 0:
            raise ValueError('only the paired start at layout zero exists')
        key = f'{VERSION}--{self.id}--s0'
        return dict(start_id=key, init=i, seed=600_000_000 + int(base.sha(key)[:7], 16),
                    slots_mm={obj: list(slot) for obj, slot in zip(self.objects, XY, strict=True)})

    def physical(self, i):
        table = self.arena
        lines = [f'(define (problem libero_{table}_manipulation)', '  (:domain robosuite)', '  (:regions']
        for obj, (x, y) in self.start(i)['slots_mm'].items():
            rect = ' '.join(f'{k/1000:.3f}' for k in (x-31, y-31, x+31, y+31))
            lines.append(f'    (slot_{obj} (:target {table}) (:ranges (({rect}))))')
        lines.extend(f'    (contain_region (:target {dest}_1))' for dest in BINS)
        lines.extend(['  )', f'  (:fixtures {table} - {table})', '  (:objects'])
        lines.extend(f'    {obj}_1 - {obj}' for obj in self.objects)
        lines.extend(['  )', '  (:init'])
        lines.extend(f'    (On {obj}_1 {table}_slot_{obj})' for obj in self.objects)
        return '\n'.join(lines + ['  )', ''])

    def compile(self, i, goal):
        if goal not in BRANCHES:
            raise ValueError('expected one of the two joint assignments')
        meta, text = super().compile(i, goal)
        return dict(meta, schema=VERSION, destinations=dict(zip('pr', BINS, strict=True))), text


SCENES = {s.id: s for table in TABLES for a, b in combinations(base.TARGETS, 2)
          for s in (SortingScene(table, a, b),)}


def export(scene_id, out):
    if scene_id not in SCENES:
        raise ValueError('unregistered two-bin scene')
    out.mkdir(parents=True, exist_ok=False)
    for branch in BRANCHES:
        meta, text = SCENES[scene_id].compile(0, branch)
        d = out/branch
        d.mkdir()
        (d/'episode.bddl').write_bytes(text.encode())
        (d/'request.json').write_bytes((base.canonical(meta)+'\n').encode())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('scenes')
    q = sub.add_parser('export')
    q.add_argument('--scene', required=True)
    q.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'scenes':
        print(*sorted(SCENES), sep='\n')
    else:
        export(args.scene, args.out)
