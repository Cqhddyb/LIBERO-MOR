"""Vertical lift, hold and replace. BDDL gives the static guard, NOT the outcome.

The judge consumes trusted post-tick measurements, never model-supplied events.
Coordinates are relative to each object's own settled reset, in um and mdeg.
"""
from itertools import product

if __package__:
    from . import vla_diag_atlas as atlas
    from .vla_diag_atlas_contact_count import PAIRS, TICKS, WALL_NS, need
else:
    import vla_diag_atlas as atlas
    from vla_diag_atlas_contact_count import PAIRS, TICKS, WALL_NS, need

VERSION = 'atlas-vertical-lift-return-v1'
STARTS = tuple(product(atlas.ARENAS, PAIRS, (-130, 130)))
HEIGHTS = (60, 120)


def generate(index, role):
    need(type(index) is int and index in range(len(STARTS)) and type(role) is int and role in range(4),
         'unknown lift task')
    room, pair, side = STARTS[index]
    stem, table, kind, _ = atlas.ARENAS[room]
    items = [*pair, 'porcelain_mug']
    zones, objects, init, atoms = {}, [], [], []
    for item, (x, y) in zip(items, [(-140, side), (-140, -side), (145, 0)], strict=True):
        zones['slot_'+item] = [x, y, 31 if room == 'main' else 2]
        zones['rest_'+item] = [x, y, 55]
        objects.append(f'    {item}_1 - {item}')
        init.append(f'    (on {item}_1 {table}_slot_{item})')
        atoms.append(['on', item+'_1', table+'_rest_'+item])
    regions = []
    for name, (x, y, w) in zones.items():
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-w, y-w, x+w, y+w))
        regions.append(f'    ({name} (:target {table}) (:ranges (({rect}))))')
    target, height = pair[role//2], HEIGHTS[role%2]
    amount = ('six', 'twelve')[role%2]
    text = (f'grasp only the {atlas.label(target)} and lift it straight up by {amount} centimeters '
            'hold it there for at least one second then lower it back to its original place '
            'release it and withdraw the hand without disturbing anything else')
    goals = ' '.join('('+' '.join(atom)+')' for atom in atoms)
    names = ' '.join(n+'_1' for n in items)
    bddl = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)', '  (:regions',
                      *regions, '  )', f'  (:fixtures {table} - {kind})', '  (:objects', *objects, '  )',
                      '  (:init', *init, '  )', f'  (:language {text})', f'  (:obj_of_interest {names})',
                      f'  (:goal (And {goals}))', ')', ''])
    job = dict(room=room, seed=438000+index, index=index, role=role, items=items, zones_mm=zones, atoms=atoms,
               instruction=text, semantic=['lift_return', target, height], bddl=atlas.sha(bddl))
    job['request'] = atlas.sha(atlas.canonical([VERSION, job, TICKS, WALL_NS]))
    return job, bddl


def score(rows, role):
    """One continuous grasp must include the dwell and low return. No credit for a toss.

    Row suffix: touch bits, two finger bits/object, original support bits, BDDL
    bits, any object-object contact, TCP z relative to highest initial top.
    A grasp attempt is a run of at least three bilateral observations.
    """
    need(type(rows) is list and len(rows) == TICKS and type(role) is int and role in range(4), 'incomplete trace')
    obj, goal = role//2, HEIGHTS[role%2]*1000
    mask = 1 << obj
    grips, held, returned, first_done = [], None, None, None
    bilateral_run = hover = longest = home = max_home = 0
    other = cross = unsupported = high_loss = 0
    peak = lateral2 = rotation = by_shift2 = by_angle = 0
    first_high_loss = None
    for tick, row in enumerate(rows, 1):
        need(type(row) is list and len(row) == 18 and all(type(v) is int and abs(v) <= 10**7 for v in row),
             'bad signal')
        touch, pads, support, zone, inter, height = row[12:]
        need(0 <= pads < 64 and all(0 <= x < 8 for x in (touch, support, zone)) and inter in (0, 1), 'bad mask')
        for k in range(3):
            x, y, z, turn = row[4*k:4*k+4]
            need(0 <= turn <= 180000 and (not pads & (3 << (2*k)) or touch & (1 << k)), 'bad pose/contact')
            if k != obj:
                by_shift2 = max(by_shift2, x*x+y*y+z*z)
                by_angle = max(by_angle, turn)
        x, y, z, angle = row[4*obj:4*obj+4]
        peak = max(z, peak)
        lateral2 = max(lateral2, x*x+y*y)
        rotation = max(rotation, angle)
        other += bool(touch & ~mask)
        unsupported += (support | mask) != 7
        cross += inter
        both = (pads >> (2*obj)) & 3 == 3
        if z > 10000 and not both:
            high_loss += 1
            first_high_loss = first_high_loss or tick
        bilateral_run = bilateral_run+1 if both else 0
        if bilateral_run == 3:
            grips.append(dict(start=tick-2, end=tick, hold=None, low=None))
        at_height = not support & mask and abs(z-goal) <= 15000
        hover = hover+1 if bilateral_run > 3 and at_height else 0
        longest = max(longest, hover)
        if bilateral_run >= 3:
            episode = grips[-1]
            episode['end'] = tick
            if hover >= 20:
                episode['hold'] = episode['hold'] or tick
                held = held or tick
            if episode['hold'] and abs(z) <= 10000:
                episode['low'] = episode['low'] or tick
                returned = returned or tick
        quiet = (touch == 0 and support == 7 and height >= 50000 and
                 x*x+y*y+z*z <= 15000**2 and angle <= 15000)
        home = home+1 if returned and quiet else 0
        max_home = max(max_home, home)
        if home == 20:
            first_done = first_done or tick
    safe = (lateral2 <= 20000**2 and rotation <= 20000 and peak <= goal+15000 and not high_loss and
            by_shift2 <= 5000**2 and by_angle <= 5000 and not unsupported and not cross)
    final = home >= 20
    return dict(strict=safe and final and len(grips) == 1 and not other,
                tolerant=safe and final and other <= 2, safe=safe, final20=final,
                nominal20=all(r[15] == 7 for r in rows[-20:]), first_hold=held, first_lowered=returned,
                first_done=first_done, lost_after_done=first_done is not None and not final,
                longest_hover=longest, longest_home=max_home, grips=grips, regrasp=len(grips) > 1,
                peak_um=peak, lateral_um2=lateral2, angle_mdeg=rotation,
                other_ticks=other, cross_ticks=cross, other_unsupported=unsupported,
                bystander_shift_um2=by_shift2, bystander_angle_mdeg=by_angle,
                high_loss_ticks=high_loss, first_high_loss=first_high_loss)
