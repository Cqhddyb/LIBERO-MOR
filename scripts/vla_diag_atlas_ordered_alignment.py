"""Order-sensitive two-object alignment. Generator and trusted 20 Hz process judge.

Only send the instruction, standard observations and budget to the policy. The
BDDL end regions, object IDs, signals and measured reset offsets are evaluator-only.
"""
from itertools import product

if __package__:
    from . import vla_diag_atlas as atlas
    from . import vla_diag_atlas_slide as slide
else:
    import vla_diag_atlas as atlas
    import vla_diag_atlas_slide as slide

VERSION = 'atlas-ordered-alignment-v1'
TRIPLES = (('butter', 'chocolate_pudding', 'alphabet_soup'),
           ('cream_cheese', 'akita_black_bowl', 'macaroni_and_cheese'))
STARTS = tuple(product(('main', 'kitchen', 'living', 'study'), TRIPLES, (-140, 140), (-90, 90)))
TICKS, WALL_NS, need = 2*slide.TICKS, 2*slide.WALL_NS, slide.need


def generate(index, first):
    """The only different BDDL line between the two requests is :language."""
    need(type(index) is int and 0 <= index < len(STARTS) and type(first) is int and first in (0, 1),
         'unknown design or order')
    room, items, side, offset = STARTS[index]
    stem, table, kind, _ = atlas.ARENAS[room]
    depth = -105
    slots = [(depth+offset, side), (depth-offset, -side), (depth, 0)]
    zones, objects, init, atoms = {}, [], [], []
    for name, (x, y) in zip(items, slots, strict=True):
        zones['slot_'+name] = [x, y, 31 if room == 'main' else 2]
        objects.append(f'    {name}_1 - {name}')
        init.append(f'    (on {name}_1 {table}_slot_{name})')
    for j in (0, 1):
        zones[f'end_{j}'] = [depth, slots[j][1], 30]
        atoms.append(['on', items[j]+'_1', f'{table}_end_{j}'])
    regions = []
    for name, (x, y, h) in zones.items():
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-h, y-h, x+h, y+h))
        regions.append(f'    ({name} (:target {table}) (:ranges (({rect}))))')
    semantic = [items[first], items[1-first], items[2]]
    a, b, c = map(atlas.label, semantic)
    instruction = (f'first slide the {a} until its center is at the same depth from the robot base as the center '
                   f'of the {c} then release it and wait one second before touching the {b} then slide the {b} '
                   f'to the same depth and withdraw the hand without disturbing the {a} '
                   f'keep the {c} still and slide both objects straight without lifting them')
    names = ' '.join(n+'_1' for n in items)
    goal = ' '.join('('+' '.join(atom)+')' for atom in atoms)
    text = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)', '  (:regions',
                      *regions, '  )', f'  (:fixtures {table} - {kind})', '  (:objects', *objects, '  )',
                      '  (:init', *init, '  )', f'  (:language {instruction})', f'  (:obj_of_interest {names})',
                      f'  (:goal (And {goal}))', ')', ''])
    job = dict(index=index, seed=389000+index, room=room, graph='--'.join((room, *items)), items=list(items),
               zones_mm=zones, first=first, semantic=semantic, instruction=instruction, atoms=atoms,
               bddl=atlas.sha(text))
    job['request'] = atlas.sha(atlas.canonical([VERSION, job, 20, TICKS, WALL_NS]))
    return job, text


def valid_gaps(gaps):
    return (type(gaps) is list and len(gaps) == 2 and all(type(x) is int and 60000 <= abs(x) <= 120000
            for x in gaps) and gaps[0]*gaps[1] < 0)


def _events(rows, j, gap):
    k, bit = 4*j, 1 << j
    sign = 1 if gap > 0 else -1
    touch = moved = window = breached = None
    progress = last = streak = peak_z = 0
    geometry, held = [], []
    for t, r in enumerate(rows, 1):
        if r[12] & bit:
            touch = touch or t
            progress += sign*(r[k]-last)
        last = r[k]
        if sum(v*v for v in r[k:k+3]) > 10000**2:
            moved = moved or t
        peak_z = max(peak_z, abs(r[k+2]))
        aligned = abs(gap+r[8]-r[k]) <= 20000
        geometry.append(aligned)
        steady = (aligned and abs(gap-r[k]) <= 20000 and abs(r[k+1]) <= 20000
                  and bool(r[14] & bit) and not (r[12] & bit))
        held.append(steady)
        streak = streak+1 if steady and r[12] == 0 and r[14] == 7 else 0
        if streak >= 20 and progress >= 1000:
            window = window or t
        if window and not steady:
            breached = breached or t
    return dict(first_touch=touch, first_move=moved, first_released20=window, first_breach=breached,
                signed_push_um=progress, peak_height_um=peak_z, final_gap_um=gap+rows[-1][8]-rows[-1][k],
                relation20=all(geometry[-20:]), held20=all(held[-20:]))


def score(rows, gaps_um, first):
    """Judge one instruction on 560 post-step rows, using measured x_C(0)-x_j(0).

    Rows follow slide.validate; times are one-based. Reversing `first` on a
    recording is an audit, never another rollout. No fixed time of handoff.
    """
    need(type(first) is int and first in (0, 1) and valid_gaps(gaps_um), 'invalid order or reset gaps')
    need(type(rows) is list and len(rows) == TICKS, 'incomplete horizon')
    for begin in range(0, TICKS, slide.TICKS):
        slide.validate(rows[begin:begin+slide.TICKS])
    need(all(r[15] < 4 for r in rows), 'invalid nominal goal')
    events = [_events(rows, j, gap) for j, gap in enumerate(gaps_um)]
    one, two = events[first], events[1-first]
    ready = one['first_released20']
    start = min((t for t in (two['first_touch'], two['first_move']) if t is not None), default=None)
    early = start is not None and (ready is None or start <= ready)
    ordered = ready is not None and start is not None and not early and two['first_released20'] is not None
    relation = all(e['relation20'] for e in events)
    released = all(e['held20'] for e in events) and all(r[12] == 0 and r[14] == 7 for r in rows[-20:])
    contacts = sum(bool(r[12] & 4) for r in rows)
    drift = max(sum(v*v for v in r[8:11]) for r in rows)
    tilt = max(max(r[3:12:4]) for r in rows)
    safe = drift <= 10000**2 and tilt <= 10000 and all(e['peak_height_um'] <= 5000 for e in events)
    path = ordered and one['first_breach'] is None and all(e['signed_push_um'] >= 1000 for e in events)
    valid = path and safe and released
    return dict(events=events, first=first, first_ready=ready, second_start=start, premature=early,
                ordered=ordered, lost_first=one['first_breach'] is not None, relation20=relation,
                nominal20=all(r[15] == 3 for r in rows[-20:]), released20=released, safe=safe,
                reference_ticks=contacts, reference_drift_um2=drift, max_tilt_mdeg=tilt,
                low_impact=valid and contacts <= 2, strict=valid and contacts == 0)
