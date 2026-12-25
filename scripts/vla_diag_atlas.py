"""Atlas transfer bank: deterministic scene/goal compiler; no existing LIBERO tasks read.

A BDDL file specifies a reset distribution, not a verified physical handover.
Only use IDs from the enumerated bank, never task names supplied to a file loader.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

VERSION = 'atlas-transfer-v1'
ARENAS = {
    # problem stem, workspace instance, fixture category, second destination
    'main': ('tabletop', 'main_table', 'table', 'basket'),
    'kitchen': ('kitchen_tabletop', 'kitchen_table', 'kitchen_table', 'wooden_tray'),
    'living': ('living_room_tabletop', 'living_room_table', 'living_room_table', 'basket'),
    'study': ('study_tabletop', 'study_table', 'study_table', 'wooden_tray'),
}
TARGETS = ('alphabet_soup', 'butter', 'chocolate_pudding', 'cream_cheese',
           'macaroni_and_cheese', 'milk', 'popcorn', 'akita_black_bowl',
           'red_coffee_mug', 'porcelain_mug')
BYSTANDER = 'white_yellow_mug'
NAMES = {'akita_black_bowl': 'black bowl', 'white_yellow_mug': 'white and yellow mug'}
# p is the plate, r is the other receiver. A and B are labels for the evaluator only.
ASSIGNMENTS = ('ap', 'ar', 'bp', 'br', 'ap-br', 'ar-bp')
# Millimetres in the workspace frame. Change both (target x receiver) slot factors;
# the fifth start is a different geometry, not a fifth wording of the same reset.
LAYOUTS = (
    ((-209, -119), (-203, 119), (23, -174), (25, 175), (156, 0)),
    ((-203, 119), (-209, -119), (23, -174), (25, 175), (156, 0)),
    ((-209, -119), (-203, 119), (25, 175), (23, -174), (156, 0)),
    ((-203, 119), (-209, -119), (25, 175), (23, -174), (156, 0)),
    ((-155, -56), (-223, 132), (71, 169), (28, -209), (191, -21)),
)


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def sha(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()


def label(obj):
    return NAMES.get(obj, obj.replace('_', ' '))


def inst(obj):
    return f'{obj}_1'


@dataclass(frozen=True)
class Scene:
    arena: str
    a: str
    b: str

    def __post_init__(self):
        if self.arena not in ARENAS or TARGETS.index(self.a) >= TARGETS.index(self.b):
            raise ValueError('Not a canonical Atlas scene')

    @property
    def id(self):
        return f'{self.arena}--{self.a}--{self.b}'

    @property
    def objects(self):
        return self.a, self.b, 'plate', ARENAS[self.arena][-1], BYSTANDER

    def assignments(self, goal):
        if goal not in ASSIGNMENTS:
            raise ValueError('Unknown goal')
        tokens = dict(zip('abpr', self.objects[:4], strict=True))
        return [(tokens[t], tokens[r]) for t, r in goal.split('-')]

    def detail(self, goal):
        assignments = self.assignments(goal)
        preds, words = [], []
        for t, r in assignments:
            on = r == 'plate'
            preds.append(['on' if on else 'in', inst(t), inst(r) if on else inst(r)+'_contain_region'])
            words.append(f"the {label(t)} {'on' if on else 'in'} the {label(r)}")
        return dict(goal=goal, instruction='put '+' and '.join(words), predicates=preds,
                    semantic_id=sha(canonical(sorted(preds))))

    def start(self, i):
        if type(i) is not int or not 0 <= i < len(LAYOUTS):
            raise ValueError('Unknown start')
        start_id = f'{VERSION}--{self.id}--s{i}'
        # Counterbalance which physical side is used in start 4 across pairs.
        xy = LAYOUTS[i]
        if i == 4 and int(sha(self.id)[0], 16) % 2:
            xy = tuple((x, -y) for x, y in xy)
        return dict(start_id=start_id, init=i, seed=63100 + int(sha(start_id)[:7], 16),
                    slots_mm={k: list(v) for k, v in zip(self.objects, xy, strict=True)})

    def physical(self, i):
        stem, table, fixture, receiver = ARENAS[self.arena]
        slots = self.start(i)['slots_mm']
        # The legacy main table sampler subtracts each object's horizontal
        # radius from its range. The other three samplers use the range as-is.
        half = 31 if self.arena == 'main' else 2
        regions, objects, init = [], [], []
        for obj, (x, y) in slots.items():
            rect = ' '.join(f'{v/1000:.3f}' for v in (x-half, y-half, x+half, y+half))
            regions.append(f'    (slot_{obj} (:target {table}) (:ranges (({rect}))))')
            objects.append(f'    {inst(obj)} - {obj}')
            init.append(f'    (On {inst(obj)} {table}_slot_{obj})')
        regions.append(f'    (contain_region (:target {inst(receiver)}))')
        return '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)',
                          '  (:regions', *regions, '  )', f'  (:fixtures {table} - {fixture})',
                          '  (:objects', *objects, '  )', '  (:init', *init, '  )'])+'\n'

    def compile(self, i, goal):
        prefix = self.physical(i)
        task = self.detail(goal)
        atoms = ' '.join('('+' '.join(p)+')' for p in task['predicates'])
        relevant = ' '.join(inst(obj) for pair in self.assignments(goal) for obj in pair)
        bddl = (prefix + f"  (:language {task['instruction']})\n  (:obj_of_interest {relevant})\n"
                f'  (:goal (And {atoms}))\n)\n')
        start = self.start(i)
        meta = dict(schema=VERSION, status='candidate', arena=self.arena, scene_id=self.id,
                    scene_task_id=f'{self.id}--{goal}', request_id=f"{start['start_id']}--{goal}",
                    physical_sha256=sha(prefix), bddl_sha256=sha(bddl), **start, **task)
        return meta, bddl


SCENES = {s.id: s for room in ARENAS for pair in combinations(TARGETS, 2) for s in [Scene(room, *pair)]}


def rows():
    for scene in SCENES.values():
        for i in range(len(LAYOUTS)):
            for goal in ASSIGNMENTS:
                yield scene.compile(i, goal)


def manifest_digest():
    digest = hashlib.sha256()
    for row, _ in rows():
        digest.update((canonical(row)+'\n').encode())
    return digest.hexdigest()


def export(scene_id, i, goal, out):
    if scene_id not in SCENES:
        raise ValueError('Unknown scene')
    meta, bddl = SCENES[scene_id].compile(i, goal)
    out.mkdir(parents=True, exist_ok=False)
    (out/'task.bddl').write_bytes(bddl.encode())
    (out/'request.json').write_bytes((canonical(meta)+'\n').encode())
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('scenes', help='print all scene IDs')
    sub.add_parser('digest', help='candidate SHA-256, not a physical result')
    m = sub.add_parser('manifest', help='create fresh candidate JSONL')
    m.add_argument('--out', required=True, type=Path)
    p = sub.add_parser('export', help='materialize one BDDL file and its evaluator-side request')
    p.add_argument('--scene', required=True)
    p.add_argument('--init', type=int, choices=range(5), required=True)
    p.add_argument('--goal', choices=ASSIGNMENTS, required=True)
    p.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.command == 'scenes':
        print('\n'.join(SCENES))
    elif args.command == 'digest':
        print(manifest_digest())
    elif args.command == 'manifest':
        digest = hashlib.sha256()
        with args.out.open('xb') as fh:
            for row, _ in rows():
                line = (canonical(row)+'\n').encode()
                fh.write(line)
                digest.update(line)
        print(digest.hexdigest())
    else:
        print(canonical(export(args.scene, args.init, args.goal, args.out)))


if __name__ == '__main__':
    main()
