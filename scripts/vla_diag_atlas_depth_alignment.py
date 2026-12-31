"""Atlas / reciprocal depth alignment. Public compiler, evaluator-only trajectory judge.

Do not send BDDL, role indices, geometry or diagnostics to a participant. Calling
score for the other role on the same rows is a counterfactual, not another run.
"""
from itertools import combinations, product

if __package__:
    from . import vla_diag_atlas as atlas
    from . import vla_diag_atlas_slide as slide
else:
    import vla_diag_atlas as atlas
    import vla_diag_atlas_slide as slide

VERSION = 'atlas-depth-alignment-v1'
ITEMS = ('butter', 'chocolate_pudding', 'cream_cheese', 'akita_black_bowl')
STARTS = tuple(product(('main', 'kitchen', 'living', 'study'), combinations(ITEMS, 2),
                       (-125, 125), (-175, -75)))
TICKS, WALL_NS, need = slide.TICKS, slide.WALL_NS, slide.need


def generate(index, role):
    """One reset design, two texts. Object order and both goal sites stay fixed."""
    need(type(index) is int and 0 <= index < len(STARTS) and type(role) is int and role in (0, 1),
         'invalid start or role')
    room, pair, side, depth = STARTS[index]
    stem, table, kind, _ = atlas.ARENAS[room]
    items = [*pair, atlas.BYSTANDER]
    slots = [[depth, side], [-250-depth, -side], [145, 0]]
    zones, init, objects, atoms = {}, [], [], []
    for name, (x, y) in zip(items, slots, strict=True):
        zones['slot_'+name] = [x, y, 31 if room == 'main' else 2]
        objects.append(f'    {name}_1 - {name}')
        init.append(f'    (on {name}_1 {table}_slot_{name})')
    for j in (0, 1):
        zones[f'end_{j}'] = [slots[1-j][0], slots[j][1], 30]
        atoms.append(['on', items[j]+'_1', f'{table}_end_{j}'])
    regions = []
    for name, (x, y, h) in zones.items():
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-h, y-h, x+h, y+h))
        regions.append(f'    ({name} (:target {table}) (:ranges (({rect}))))')
    goal, ref = items[role], items[1-role]
    instruction = (f'slide only the {atlas.label(goal)} without lifting it until its center is at the same '
                   f'depth from the robot base as the center of the {atlas.label(ref)} '
                   'then withdraw the hand and leave the other objects still')
    text = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)',
                      '  (:regions', *regions, '  )', f'  (:fixtures {table} - {kind})', '  (:objects',
                      *objects, '  )', '  (:init', *init, '  )', f'  (:language {instruction})',
                      f'  (:obj_of_interest {goal}_1 {ref}_1)',
                      '  (:goal (And ('+' '.join(atoms[role])+')))', ')', ''])
    meta = dict(index=index, seed=367000+index, room=room, graph='--'.join((room, *items)), items=items,
                zones_mm=zones, role=role, semantic=[goal, ref], instruction=instruction, atoms=atoms,
                bddl=atlas.sha(text))
    meta['request'] = atlas.sha(atlas.canonical([VERSION, meta, 20, TICKS, WALL_NS]))
    return meta, text


def score(rows, gap_um, role):
    """Use x_B(0) - x_A(0), in micrometres, not the nominal slot distance.

    Rows: 3 * (dx, dy, dz in um, gravity tilt in mdeg), robot bits,
    finger pairs, original-support bits, nominal-zone bits. One row per physical
    action. The 20th consecutive qualifying sample closes a window (one-based).
    A protected contact with two other objects on the same tick counts once.
    """
    need(type(role) is int and role in (0, 1) and type(gap_um) is int and 70000 <= abs(gap_um) <= 130000,
         'invalid role or measured start')
    slide.validate(rows)
    need(all(row[15] < 4 for row in rows), 'unknown nominal predicate')
    k, q, mask = 4*role, 4*(1-role), 1 << role
    delta = gap_um if role == 0 else -gap_um
    sign = 1 if delta > 0 else -1
    first = target = other = None
    first_mask = contact_um = previous = bilateral = protected = 0
    height = tilt = drift2 = lean = 0
    streak = aligned = 0
    window = relation_window = strict_window = None
    lost = False
    for t, row in enumerate(rows, 1):
        robot, fingers, support, _ = row[12:]
        if robot and first is None:
            first, first_mask = t, robot
        if robot & mask:
            target = target or t
            # Net signed increments over contact ticks; oscillations are not extra progress.
            contact_um += sign*(row[k]-previous)
        previous = row[k]
        if robot & (7 ^ mask):
            protected += 1
            other = other or t
        bilateral += ((fingers >> (2*role)) & 3) == 3
        height, tilt = max(height, abs(row[k+2])), max(tilt, row[k+3])
        for offset in (q, 8):
            drift2 = max(drift2, sum(v*v for v in row[offset:offset+3]))
            lean = max(lean, row[offset+3])
        relation = abs(gap_um+row[4]-row[0]) <= 20000
        aligned = aligned+1 if relation else 0
        if aligned >= 20:
            relation_window = relation_window or t
        released = (relation and abs(row[k]-delta) <= 20000 and abs(row[k+1]) <= 20000
                    and support == 7 and robot == 0)
        streak = streak+1 if released else 0
        if streak >= 20:
            window = window or t
        safe = height <= 5000 and max(tilt, lean) <= 10000 and drift2 <= 10000**2
        witnessed = streak >= 20 and contact_um >= 1000 and safe
        strict = witnessed and not protected
        if strict:
            strict_window = strict_window or t
        elif strict_window is not None:
            lost = True
    return dict(relation20=aligned >= 20, released20=streak >= 20, nominal20=all(r[15] & mask for r in rows[-20:]),
                strict=strict, low_impact=witnessed and protected <= 2, safe=safe,
                first_touch=first, first_mask=first_mask, first_target=target, first_other=other,
                other_first=other is not None and (target is None or other < target),
                other_ticks=protected, bilateral_ticks=bilateral, contact_progress_um=contact_um,
                first_relation20=relation_window, first_released20=window, first_strict20=strict_window,
                ever_lost=lost, lost_at_end=strict_window is not None and not strict,
                max_height_um=height, max_tilt_mdeg=tilt, protected_um2=drift2, protected_mdeg=lean,
                final_gap_um=gap_um+rows[-1][4]-rows[-1][0], final_target_error_um=rows[-1][k]-delta)
