"""Two objects × two bins. Export four evaluator-side tasks sharing one start.

Generation is not admission. Only the natural-language instruction is a policy
input; body names, predicates, branch IDs and the seed stay with the evaluator.
"""
from __future__ import annotations

import argparse
from pathlib import Path

if __package__:
    from . import vla_diag_atlas_table_sorting as tables
else:
    import vla_diag_atlas_table_sorting as tables

base = tables.base
SHARED = ('ap-bp', 'ar-br')
SPLIT = tables.low.BRANCHES
GOALS = ('ap-bp', 'ap-br', 'ar-bp', 'ar-br')
VERSION = 'atlas-destination-square-v1'


class DestinationSquare(tables.TableSorting):
    def assignments(self, goal):
        if goal not in SHARED:
            # Includes single atoms needed by the physics and contact monitors.
            return super().assignments(goal)
        receiver = tables.low.BINS[SHARED.index(goal)]
        return [(self.a, receiver), (self.b, receiver)]

    def compile(self, i, goal):
        if goal not in SHARED:
            return super().compile(i, goal)  # preserve both legacy BDDLs byte for byte
        meta, _ = base.Scene.compile(self, i, goal)
        atoms = ' '.join('('+' '.join(p)+')' for p in meta['predicates'])
        interest = dict.fromkeys(base.inst(x) for pair in self.assignments(goal) for x in pair)
        text = (self.physical(i)+f"  (:language {meta['instruction']})\n"
                f"  (:obj_of_interest {' '.join(interest)})\n  (:goal (And {atoms}))\n)\n")
        return dict(meta, schema=VERSION, destinations=dict(zip('pr', tables.low.BINS, strict=True)),
                    bddl_sha256=base.sha(text)), text


SCENES = {k:DestinationSquare(v.arena, v.a, v.b) for k,v in tables.SCENES.items()}


def edges():
    """Return (changed object index, tray endpoint, basket endpoint) once per edge."""
    for axis in (0, 1):
        for left in GOALS:
            a = left.split('-')
            if a[axis][1] == 'p':
                a[axis] = a[axis][0]+'r'
                yield axis, left, '-'.join(a)


def export(scene_id, folder):
    scene = SCENES[scene_id]
    folder.mkdir(parents=True, exist_ok=False)
    for goal in GOALS:
        meta, text = scene.compile(0, goal)
        target = folder/goal
        target.mkdir()
        (target/'episode.bddl').write_bytes(text.encode())
        (target/'request.json').write_bytes((base.canonical(meta)+'\n').encode())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scene', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    export(args.scene, args.out)
