"""Atlas slide: generated, opposite-direction tabletop requests and a private process judge.

The BDDL On predicate provides a nominal region, NOT the task score. Score only
from a complete observation stream of the unmodified scene. No task registry.
"""
from __future__ import annotations

from itertools import combinations, product

if __package__:
    from . import vla_diag_atlas as base
else:
    import vla_diag_atlas as base

VERSION = 'atlas-signed-slide-v1'
ITEMS = ('butter', 'chocolate_pudding', 'cream_cheese', 'macaroni_and_cheese')
STARTS = tuple(product(('main', 'kitchen', 'living', 'study'), combinations(ITEMS, 2)))
GOALS = ((0, 1), (0, -1), (1, 1), (1, -1))
TICKS = 280
WALL_NS = 120_000_000_000


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def generate(index, goal):
    """Return trusted metadata and generated BDDL. Only send the instruction to the policy."""
    need(type(index) is int and 0 <= index < len(STARTS) and type(goal) is int and 0 <= goal < 4,
         'unknown start or direction')
    room, pair = STARTS[index]
    stem, table, kind, _ = base.ARENAS[room]
    items = (*pair, base.BYSTANDER)
    side = 115 if index % 2 else -115
    slots = ((-135, side), (-135, -side), (140, 0))
    regions, objects, init = [], [], []

    def zone(name, x, y, h):
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-h, y-h, x+h, y+h))
        regions.append(f'    ({name} (:target {table}) (:ranges (({rect}))))')

    for name, (x, y) in zip(items, slots, strict=True):
        zone('slot_'+name, x, y, 31 if room == 'main' else 2)
        objects.append(f'    {name}_1 - {name}')
        init.append(f'    (on {name}_1 {table}_slot_{name})')
    atoms = []
    for n, (j, sign) in enumerate(GOALS):
        x, y = slots[j]
        zone(f'end_{n}', x+sign*100, y, 30)
        atoms.append(['on', items[j]+'_1', f'{table}_end_{n}'])
    j, sign = GOALS[goal]
    direction = 'away from' if sign == 1 else 'toward'
    prompt = (f'slide the {base.label(items[j])} straight {direction} the robot base by about ten centimeters '
              'without lifting it then withdraw the hand and leave the other objects still')
    text = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)',
                      '  (:regions', *regions, '  )', f'  (:fixtures {table} - {kind})', '  (:objects',
                      *objects, '  )', '  (:init', *init, '  )', f'  (:language {prompt})',
                      f'  (:obj_of_interest {items[j]}_1)', '  (:goal (And ('+' '.join(atoms[goal])+')))', ')', ''])
    meta = dict(index=index, room=room, items=list(items), seed=213000+index, goal=goal,
                semantic=[VERSION, items[j], sign], instruction=prompt, atoms=atoms,
                bddl=base.sha(text), graph='--'.join((room, *items)))
    meta['request'] = base.sha(base.canonical([VERSION, meta, 20, TICKS]))
    return meta, text


def _run(seq, n):
    count = 0
    for t, yes in enumerate(seq, 1):
        count = count + 1 if yes else 0
        if count >= n:
            return t
    return None


def validate(rows):
    """280 post-step records; no states, actions or target labels go to a client.

    Per object: signed xyz displacement (micrometres), unsigned change of gravity
    in its local frame (millidegrees). Then robot touch, fingers (2 bits/body),
    support from the original surface and nominal On predicates (4 bits).
    """
    need(type(rows) is list and len(rows) == TICKS, 'incomplete physical horizon')
    for row in rows:
        need(type(row) is list and len(row) == 16 and all(type(x) is int for x in row), 'bad channels')
        robot, fingers, support, nominal = row[12:]
        need(0 <= robot < 8 and 0 <= fingers < 64 and 0 <= support < 8 and 0 <= nominal < 16,
             'bad mask')
        for i in range(3):
            need(0 <= row[4*i+3] <= 180000 and all(abs(v) <= 10000000 for v in row[4*i:4*i+3]),
                 'bad pose')
            need(not (fingers >> (2*i) & 3) or robot & (1 << i), 'unknown finger contact')


def score(rows, goal):
    """Pure recount. Same physical rows can be rejudged, not re-counted as trials."""
    validate(rows)
    need(type(goal) is int and 0 <= goal < 4, 'invalid goal')
    j, sign = GOALS[goal]
    k = 4*j
    mask = 1 << j
    other = 7 ^ mask
    touch = [(r[13] >> (2*j)) & 3 for r in rows]
    support = [bool(r[14] & mask) for r in rows]
    zone = [70000 <= sign*r[k] <= 130000 and abs(r[k+1]) <= 30000 for r in rows]
    released = [z and s and not r[12] for z, s, r in zip(zone, support, rows, strict=True)]
    drift = max(sum(x*x for x in r[i:i+3]) for r in rows for i in (0, 4, 8) if i != k)
    tilt = max(r[i+3] for r in rows for i in (0, 4, 8) if i != k)
    height = max(abs(r[k+2]) for r in rows)
    lean = max(r[k+3] for r in rows)
    other_touch = sum(bool(r[12] & other) for r in rows)
    first_contact = _run(touch, 1)
    # Incidental contact after arrival is not evidence of pushing. Include
    # the outgoing interval at release, but never a free approach interval.
    first_zone = _run(zone, 1)
    signed_push = sum(sign*(rows[i+1][k]-rows[i][k]) for i in range(TICKS-1) if touch[i])
    pushed = (first_contact is not None and (first_zone is None or first_contact <= first_zone)
              and signed_push >= 1000)
    pinch = _run((x == 3 for x in touch), 3)
    airborne = _run((not s for s in support), 3)
    first_window = _run(released, 20)
    terminal = all(released[-20:])
    path_ok = (pushed and pinch is None and airborne is None and height <= 5000
               and lean <= 10000 and drift <= 10000**2 and tilt <= 10000)
    tolerant = terminal and path_ok
    return dict(first_contact=first_contact, finger_ticks=sum(map(bool, touch)), pinch3=pinch,
                off_surface3=airborne, peak_z_um=height, peak_tilt_mdeg=lean, other_um2=drift,
                other_mdeg=tilt, other_contact_ticks=other_touch, signed_end_um=sign*rows[-1][k],
                signed_push_um=signed_push, pushed=pushed, first_zone=first_zone,
                zone_lost=any(zone) and not zone[-1],
                first_window=first_window, window_lost=first_window is not None and not terminal,
                terminal=terminal, nominal20=all(bool(r[15] & (1 << goal)) for r in rows[-20:]),
                contact_at_return=bool(touch[149]), contact_across_return=bool(touch[149] and touch[150]),
                path_ok=path_ok, tolerant=tolerant, strict=tolerant and other_touch == 0)
