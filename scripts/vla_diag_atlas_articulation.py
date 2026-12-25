"""Atlas articulation bank. BDDL describes the endpoint only; score order on the full trace."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from itertools import product
import math
from pathlib import Path

from vla_diag_atlas import ARENAS, canonical, inst, sha

VERSION = 'atlas-articulation-v1'
ROOMS = ('main', 'kitchen', 'study')
CABINETS = ('wooden_cabinet', 'white_cabinet')
BYSTANDERS = ('white_yellow_mug', 'butter')
LEVELS = ('top', 'middle', 'bottom')
INITIAL = ('none', *LEVELS)
STOVE = 'flat_stove'
# (cabinet, knob, bystander), in workspace mm. The burner extends along +X.
LAYOUTS = (
    ((65, -176), (-100, 172), (-200, 0)),
    ((65, 176), (-100, -172), (-200, 0)),
    ((107, -195), (-46, 157), (-214, -25)),
    ((107, 195), (-46, -157), (-214, 25)),
    ((36, -205), (-132, 184), (180, -8)),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def joint_truth(q):
    """The native predicates are not complements. Values in the dead band satisfy neither."""
    require(len(q) == 4 and all(type(x) in (int, float) and math.isfinite(x) for x in q), 'four finite joints')
    out = {'on': q[3] >= .5, 'off': q[3] < 0}
    for level, x in zip(LEVELS, q[:3], strict=True):
        out['open_'+level] = x < -.14
        out['close_'+level] = x > 0
    return out


def axis(code):
    return 3 if code in ('on', 'off') else LEVELS.index(code.split('_')[1])


def score(start, actions, handover, path, *, horizon):
    """Evaluator only. Each row is top, middle, bottom in metres, then knob in radians."""
    require(type(horizon) is int and horizon >= 10 and len(path) == horizon, 'incomplete or invalid horizon')
    require(tuple(actions) in start.programs(), 'not applicable')
    require(all(joint_truth(handover)[c] for c in start.initial()), 'wrong start')
    traces = [joint_truth(q) for q in path]
    first = {}
    for c in actions:
        first[c] = next((i for i in range(3,horizon+1) if all(r[c] for r in traces[i-3:i])), None)
    end = [all(r[c] for c in actions) for r in traces]
    terminal = all(end[-10:])
    once = any(all(end[i-10:i]) for i in range(10,horizon+1))
    order = None
    if len(actions) == 2:
        a,b = (first[c] for c in actions)
        order = ('missing' if a is None or b is None else 'simultaneous' if a == b
                 else 'in_order' if a < b else 'reversed')
    extra = {k: max(abs(q[j]-handover[j]) for q in path)
             for j,k in enumerate((*LEVELS, 'knob')) if j not in map(axis, actions)}
    moved = sorted(k for k,x in extra.items() if x > (.1 if k == 'knob' else .01))
    return dict(terminal=terminal, first_stable=first, order=order, held_then_lost=once and not terminal,
                requested_sequence=terminal and order in (None,'in_order'),
                unrequested_excursions=extra, disturbed=moved)


@dataclass(frozen=True)
class Scene:
    room: str
    cabinet: str
    bystander: str

    def __post_init__(self):
        require(self.room in ROOMS and self.cabinet in CABINETS and self.bystander in BYSTANDERS, 'scene')

    @property
    def id(self):
        return '--'.join((self.room,self.cabinet,STOVE,self.bystander))

    def predicate(self, code):
        if code in ('on','off'):
            return ['turn'+code, inst(STOVE)]
        verb,level = code.split('_')
        require(verb in ('open','close') and level in LEVELS, 'drawer')
        return [verb, f'{inst(self.cabinet)}_{level}_region']


SCENES = {s.id:s for s in (Scene(*x) for x in product(ROOMS,CABINETS,BYSTANDERS))}


def words(code):
    if code in ('on','off'):
        return 'turn '+code+' the stove'
    verb,level = code.split('_')
    return verb+' the '+level+' drawer'


@dataclass(frozen=True)
class Start:
    scene: Scene
    layout: int
    opened: str
    knob_on: bool

    def __post_init__(self):
        require(type(self.layout) is int and 0 <= self.layout < len(LAYOUTS) and
                self.opened in INITIAL and type(self.knob_on) is bool, 'layout or joint setting')

    @property
    def id(self):
        return f"{VERSION}--{self.scene.id}--s{self.layout}--{self.opened}--{'on' if self.knob_on else 'off'}"

    def initial(self):
        return tuple(('open_' if x == self.opened else 'close_') + x for x in LEVELS) + (
            'on' if self.knob_on else 'off',)

    def programs(self):
        drawers = (['open_'+k for k in LEVELS] if self.opened == 'none' else ['close_'+self.opened])
        toggle = 'off' if self.knob_on else 'on'
        return [*( (x,) for x in drawers ), (toggle,),
                *((x,toggle) for x in drawers), *((toggle,x) for x in drawers)]

    def physical(self):
        s = self.scene
        stem,table,kind,_ = ARENAS[s.room]
        objects = (s.cabinet,STOVE,s.bystander)
        regions, init = [], []
        for obj,(x,y) in zip(objects,LAYOUTS[self.layout],strict=True):
            half = 31 if s.room == 'main' and obj == s.bystander else 2
            rect = ' '.join(f'{v/1000:.3f}' for v in (x-half,y-half,x+half,y+half))
            yaw = ' (:yaw_rotation ((-1.570796326795 -1.570796326795)))' if obj == s.cabinet else ''
            regions.append(f'    (slot_{obj} (:target {table}) (:ranges (({rect}))){yaw})')
            init.append(f'    (on {inst(obj)} {table}_slot_{obj})')
        regions.extend(f'    ({l}_region (:target {inst(s.cabinet)}))' for l in LEVELS)
        init.extend('    ('+' '.join(s.predicate(c))+')' for c in self.initial())
        return '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)',
                          '  (:regions', *regions,'  )', f'  (:fixtures {table} - {kind}',
                          f'    {inst(s.cabinet)} - {s.cabinet} {inst(STOVE)} - {STOVE})',
                          f'  (:objects {inst(s.bystander)} - {s.bystander})',
                          '  (:init', *init,'  )'])+'\n'

    def compile(self, actions):
        actions = tuple(actions)
        require(actions in self.programs(), 'not an applicable action sequence')
        order_id = '-then-'.join(actions)
        instruction = ' then '.join(map(words,actions))
        prefix = self.physical()
        # Order reversal changes only language, not the order of predicates or interest list.
        ps = sorted(self.scene.predicate(c) for c in actions)
        goal = ' '.join('('+' '.join(p)+')' for p in ps)
        interest = ' '.join(sorted({inst(STOVE if axis(c)==3 else self.scene.cabinet) for c in actions}))
        bddl = (prefix+f'  (:language {instruction})\n  (:obj_of_interest {interest})\n'
                f'  (:goal (And {goal}))\n)\n')
        m = dict(schema=VERSION, status='candidate', scene_id=self.scene.id, start_id=self.id,
                 request_id=self.id+'--'+order_id, seed=63300+int(sha(self.id)[:7],16),
                 actions=list(actions), initial=list(self.initial()), instruction=instruction,
                 predicates=ps, endpoint_id=sha(canonical(ps)), physical_sha256=sha(prefix),
                 bddl_sha256=sha(bddl))
        return m,bddl


def starts():
    for x in product(SCENES.values(), range(len(LAYOUTS)), INITIAL, (False,True)):
        yield Start(*x)


def rows():
    for start in starts():
        for actions in start.programs():
            yield start.compile(actions)


def export(request_id, out):
    for s in starts():
        if not request_id.startswith(s.id+'--'):
            continue
        m,text = s.compile(request_id[len(s.id)+2:].split('-then-'))
        require(m['request_id'] == request_id, 'wrong request')
        out.mkdir(parents=True,exist_ok=False)
        (out/'task.bddl').write_bytes(text.encode())
        (out/'request.json').write_bytes((canonical(m)+'\n').encode())
        return m
    raise ValueError('unknown start')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    modes = p.add_subparsers(dest='mode', required=True)
    modes.add_parser('ids')
    for name in ('manifest','export'):
        q = modes.add_parser(name)
        q.add_argument('--out', type=Path, required=True)
        if name == 'export':
            q.add_argument('--id',required=True)
    a = p.parse_args()
    if a.mode == 'ids':
        for m,_ in rows():
            print(m['request_id'])
    elif a.mode == 'manifest':
        with a.out.open('xb') as f:
            for m,_ in rows():
                f.write((canonical(m)+'\n').encode())
    else:
        print(canonical(export(a.id,a.out)))
