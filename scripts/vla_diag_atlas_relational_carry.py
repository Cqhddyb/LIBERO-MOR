"""A relational carry-and-return task, judged from trusted post-action measurements.

Only the instruction and ordinary observations are for the policy.  The reference
is the settled B - A vector in micrometres, never the position after being moved.
The signal rows use the same 18 integer columns as the vertical-lift panel.
"""
from itertools import product
from math import sqrt

if __package__:
    from . import vla_diag_atlas as atlas
    from .vla_diag_atlas_contact_count import PAIRS, TICKS, WALL_NS, need
else:
    import vla_diag_atlas as atlas
    from vla_diag_atlas_contact_count import PAIRS, TICKS, WALL_NS, need

VERSION = 'atlas-relational-carry-v1'
STARTS = tuple(product(atlas.ARENAS, PAIRS, (-125, 125)))
DIRECTIONS = ('toward', 'away from')


def generate(index, role):
    need(type(index) is int and index in range(len(STARTS)) and type(role) is int and role in range(4),
         'unknown carry task')
    room, pair, y = STARTS[index]
    stem, table, kind, _ = atlas.ARENAS[room]
    items = [*pair, 'popcorn']
    zones, regions, init, atoms = {}, [], [], []
    for name, (x, side) in zip(items, [(-135, y), (-135, -y), (145, 0)], strict=True):
        zones['slot_'+name] = [x, side, 31 if room == 'main' else 2]
        zones['rest_'+name] = [x, side, 55]
        init.append(f'    (on {name}_1 {table}_slot_{name})')
        atoms.append(['on', name+'_1', table+'_rest_'+name])
    for name, (x, side, w) in zones.items():
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-w, side-w, x+w, side+w))
        regions.append(f'    ({name} (:target {table}) (:ranges (({rect}))))')
    target, reference = pair[role//2], pair[1-role//2]
    direction = DIRECTIONS[role%2]
    text = (f'lift the {atlas.label(target)} straight up seven centimeters then carry it horizontally '
            f'eight centimeters {direction} the {atlas.label(reference)} hold there for at least one second '
            'move back before lowering it to its original spot then release and withdraw without disturbing anything else')
    goals = ' '.join('('+' '.join(atom)+')' for atom in atoms)
    objects = [f'    {name}_1 - {name}' for name in items]
    names = ' '.join(n+'_1' for n in items)
    bddl = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)', '  (:regions',
                      *regions, '  )', f'  (:fixtures {table} - {kind})', '  (:objects', *objects, '  )',
                      '  (:init', *init, '  )', f'  (:language {text})', f'  (:obj_of_interest {names})',
                      f'  (:goal (And {goals}))', ')', ''])
    job = dict(room=room, seed=475000+index, index=index, role=role, items=items, zones_mm=zones, atoms=atoms,
               instruction=text, semantic=['carry_return', target, direction, reference], bddl=atlas.sha(bddl))
    job['request'] = atlas.sha(atlas.canonical([VERSION, job, TICKS, WALL_NS]))
    return job, bddl


def axis(line_um, role):
    """Signed outward direction for this instruction, not a fixed left/right slot."""
    need(type(role) is int and role in range(4) and type(line_um) is list and len(line_um) == 2 and
         all(type(n) is int for n in line_um), 'bad settled reference or role')
    x, y = line_um
    norm2 = x*x+y*y
    need(150000**2 <= norm2 <= 400000**2, 'invalid initial separation')
    sign = 1 if role in (0, 3) else -1
    return sign*x, sign*y, norm2


def score(rows, role, line_um):
    return _judge(rows, role, line_um, vertical=False)


def vertical_witness(rows, line_um):
    """Only for checking the A-only control, never an alternative pass rule."""
    return _judge(rows, 0, line_um, vertical=True)


def _judge(rows, role, line_um, vertical):
    ax, ay, length2 = axis(line_um, role)
    need(type(rows) is list and len(rows) == TICKS, 'incomplete trace')
    obj = role//2
    mask = 1 << obj
    grips = []
    bilateral = dwell = longest = quiet_run = best_quiet = 0
    first_done = first_loss = None
    returned = None
    home_limit = 20000 if vertical else 15000
    peak = peak_dot = back_dot = cross_peak = turn = by_shift2 = by_turn = 0
    loss = by_touch = unsupported = inter_ticks = outside = 0
    for tick, row in enumerate(rows, 1):
        need(type(row) is list and len(row) == 18 and all(type(v) is int and abs(v) <= 10**7 for v in row),
             'malformed signal')
        touch, pads, support, zone, inter, clearance = row[12:]
        need(0 <= pads < 64 and all(0 <= v < 8 for v in (touch, support, zone)) and inter in (0, 1), 'bad mask')
        for k in range(3):
            x, y, z, rot = row[k*4:k*4+4]
            need(0 <= rot <= 180000 and (not pads & (3 << (2*k)) or touch & (1 << k)), 'invalid angle/contact')
            if k != obj:
                by_shift2 = max(by_shift2, x*x+y*y+z*z)
                by_turn = max(by_turn, rot)
        x, y, z, rot = row[obj*4:obj*4+4]
        dot, cross = ax*x+ay*y, abs(ax*y-ay*x)
        peak_dot, back_dot, cross_peak = max(peak_dot, dot), max(back_dot, -dot), max(cross_peak, cross)
        peak, turn = max(peak, z), max(turn, rot)
        by_touch += bool(touch & ~mask)
        unsupported += (support | mask) != 7
        inter_ticks += inter
        both = (pads >> (2*obj)) & 3 == 3
        if z > 10000 and not both:
            loss += 1
            first_loss = first_loss or tick
        bilateral = bilateral+1 if both else 0
        if bilateral == 3:
            grips.append(dict(start=tick-2, end=tick, lifted=None, held=None, back=None, low=None))
        above = 55000 <= z <= 85000 and not support & mask
        home = x*x+y*y <= home_limit**2
        # Exact integer comparisons even on diagonal lines; rounding only for display.
        waypoint = dot > 0 and 65000**2*length2 <= dot*dot <= 95000**2*length2 and cross*cross <= 15000**2*length2
        if vertical:
            outside += not home
        else:
            outside += (cross*cross > 15000**2*length2 or
                        dot*dot > (15000 if dot < 0 else 95000)**2*length2 or
                        (not home and not (above and bilateral > 3 and grips[-1]['lifted'])))
        if bilateral >= 3:
            grip = grips[-1]
            grip['end'] = tick
            if bilateral > 3 and above and home:
                grip['lifted'] = grip['lifted'] or tick
            dwell = dwell+1 if grip['lifted'] and above and (home if vertical else waypoint) else 0
            longest = max(longest, dwell)
            if dwell == 20:
                grip['held'] = grip['held'] or tick
            if grip['held'] and above and home:
                grip['back'] = grip['back'] or tick
            if grip['back'] and home and abs(z) <= 10000:
                grip['low'] = grip['low'] or tick
                returned = returned or tick
        else:
            dwell = 0
        quiet = (touch == 0 and support == 7 and clearance >= 50000 and
                 x*x+y*y+z*z <= 15000**2 and rot <= 15000)
        quiet_run = quiet_run+1 if returned and quiet else 0
        best_quiet = max(best_quiet, quiet_run)
        if quiet_run == 20:
            first_done = first_done or tick
    safe = (not outside and not loss and peak <= 85000 and turn <= 20000 and not inter_ticks and
            not unsupported and by_shift2 <= 5000**2 and by_turn <= 5000)
    final = quiet_run >= 20
    return dict(strict=safe and final and len(grips) == 1 and not by_touch,
                tolerant=safe and final and by_touch <= 2, safe=safe, final20=final,
                nominal20=all(r[15] == 7 for r in rows[-20:]), first_done=first_done,
                lost_after_done=first_done is not None and not final, longest_dwell=longest,
                longest_home=best_quiet, grips=grips, regrasp=len(grips) > 1, first_lowered=returned,
                peak_um=peak, forward_um=round(peak_dot/sqrt(length2)), reverse_um=round(back_dot/sqrt(length2)),
                cross_um=round(cross_peak/sqrt(length2)), outside_ticks=outside, angle_mdeg=turn,
                other_ticks=by_touch, cross_ticks=inter_ticks, other_unsupported=unsupported,
                bystander_shift_um2=by_shift2, bystander_angle_mdeg=by_turn,
                high_loss_ticks=loss, first_high_loss=first_loss)
