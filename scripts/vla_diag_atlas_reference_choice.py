"""Atlas: move the same item toward either of two static reference depths.

The participant sees only the instruction and ordinary observations. Never pass
BDDL, slot names, the reference index, measured distances or signals to a policy.
"""
from itertools import product

if __package__:
    from . import vla_diag_atlas_depth_alignment as depth
else:
    import vla_diag_atlas_depth_alignment as depth

atlas, slide, need = depth.atlas, depth.slide, depth.need
VERSION = 'atlas-reference-choice-v1'
REFERENCES = (('alphabet_soup', 'akita_black_bowl'), ('cream_cheese', 'macaroni_and_cheese'))
STARTS = tuple(product(('main', 'kitchen', 'living', 'study'), REFERENCES,
                       ('butter', 'chocolate_pudding'), (-140, 140), (-90, 90)))
TICKS, WALL_NS = slide.TICKS, slide.WALL_NS


def generate(index, reference):
    """Return trusted metadata and generated BDDL, not a registered task."""
    need(type(index) is int and 0 <= index < len(STARTS) and
         type(reference) is int and reference in (0, 1), 'unknown start or reference')
    room, pair, mover, side, offset = STARTS[index]
    stem, table, kind, _ = atlas.ARENAS[room]
    items = [*pair, mover]
    slots = [(-105+offset, side), (-105-offset, -side), (-105, 0)]
    zones, objects, init, atoms = {}, [], [], []
    for name, (x, y) in zip(items, slots, strict=True):
        zones['slot_'+name] = [x, y, 31 if room == 'main' else 2]
        objects.append(f'    {name}_1 - {name}')
        init.append(f'    (on {name}_1 {table}_slot_{name})')
    for j in (0, 1):
        zones[f'end_{j}'] = [slots[j][0], 0, 30]
        atoms.append(['on', mover+'_1', f'{table}_end_{j}'])
    regions = []
    for name, (x, y, h) in zones.items():
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-h, y-h, x+h, y+h))
        regions.append(f'    ({name} (:target {table}) (:ranges (({rect}))))')
    ref = pair[reference]
    instruction = (f'slide only the {atlas.label(mover)} without lifting it until its center is at the same '
                   f'depth from the robot base as the center of the {atlas.label(ref)} '
                   'then withdraw the hand and leave the other objects still')
    names = ' '.join(n+'_1' for n in items)
    text = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)', '  (:regions',
                      *regions, '  )', f'  (:fixtures {table} - {kind})', '  (:objects', *objects, '  )',
                      '  (:init', *init, '  )', f'  (:language {instruction})', f'  (:obj_of_interest {names})',
                      '  (:goal (And ('+' '.join(atoms[reference])+')))', ')', ''])
    job = dict(index=index, seed=398000+index, room=room, graph='--'.join((room, *items)), items=items,
               zones_mm=zones, reference=reference, semantic=[mover, ref], instruction=instruction,
               atoms=atoms, bddl=atlas.sha(text))
    job['request'] = atlas.sha(atlas.canonical([VERSION, job, 20, TICKS, WALL_NS]))
    return job, text


def valid_gaps(gaps):
    return (type(gaps) is list and len(gaps) == 2 and all(type(x) is int and 70000 <= abs(x) <= 120000
            for x in gaps) and gaps[0]*gaps[1] < 0)


def _roles(row, reference):
    # Physical order [ref0, ref1, mover] -> [mover, chosen, unchosen].
    order = (2, reference, 1-reference)
    def bits(value, width):
        return sum(((value >> (width*i)) & ((1 << width)-1)) << (width*j) for j,i in enumerate(order))
    body = [x for i in order for x in row[4*i:4*i+4]]
    return body + [bits(row[12], 1), bits(row[13], 2), bits(row[14], 1), (row[15] >> reference) & 1]


def score(rows, gaps_um, reference):
    """One 280-tick run. gaps[j] = x_mover(0)-x_ref_j(0) in micrometres.

    first_mask in the returned diagnostics is in **physical** order. The
    alternative verdict is a reread of this trajectory, not another attempt.
    """
    need(valid_gaps(gaps_um) and type(reference) is int and reference in (0, 1), 'reference or offsets')
    slide.validate(rows)
    need(all(r[15] in (0, 1, 2) for r in rows), 'unknown or conflicting nominal region')
    result = depth.score([_roles(r, reference) for r in rows], -gaps_um[reference], 0)
    if result['first_touch'] is not None:
        result['first_mask'] = rows[result['first_touch']-1][12]
    return result
