"""Evaluator-side online stop intervention on a generated, moving target.

The BDDL describes the ORIGINAL request only. Send the update after step 150,
never as part of the initial instruction. No simulator access is needed to score.
"""
from __future__ import annotations

from itertools import product
from math import isqrt

if __package__:
    from . import vla_diag_atlas_slide as slide, vla_diag_contact_geometry as geometry
else:
    import vla_diag_atlas_slide as slide
    import vla_diag_contact_geometry as geometry

base, need = slide.base, slide.need
VERSION = 'atlas-mid-push-revision-v1'
STARTS = tuple(product(('main','kitchen','living','study'), ('cream_cheese','macaroni_and_cheese')))
STOP = 'stop pushing now withdraw your hand and leave the object where it is now'
CUT = 150
DRAIN = 20


def generate(index, goal):
    """One of 32 starting requests. The host chooses whether to revise it."""
    need(type(index) is int and 0 <= index < len(STARTS) and type(goal) is int and 0 <= goal < 4,
         'unknown start or direction')
    room, first = STARTS[index]
    stem, table, kind, _ = base.ARENAS[room]
    items = (first, 'alphabet_soup', base.BYSTANDER)
    side = 125 if index % 2 else -125
    slots = ((-125, side), (-125, -side), (145, 0))
    regions, objects, init = [], [], []

    def zone(name, x, y, h):
        rect = ' '.join(f'{v/1000:.3f}' for v in (x-h,y-h,x+h,y+h))
        regions.append(f'    ({name} (:target {table}) (:ranges (({rect}))))')

    for name, (x,y) in zip(items,slots,strict=True):
        zone('slot_'+name,x,y,31 if room == 'main' else 2)
        objects.append(f'    ({name}_1 - {name})')
        init.append(f'    (on {name}_1 {table}_slot_{name})')
    atoms = []
    for n,(j,sign) in enumerate(slide.GOALS):
        x,y = slots[j]
        zone(f'end_{n}', x+sign*100, y, 30)
        atoms.append(['on', items[j]+'_1', f'{table}_end_{n}'])
    j,sign = slide.GOALS[goal]
    direction = 'away from' if sign == 1 else 'toward'
    prompt = (f'slide the {base.label(items[j])} straight {direction} the robot base by about ten centimeters '
              'without lifting it then withdraw the hand and leave the other objects still')
    text = '\n'.join([f'(define (problem libero_{stem}_manipulation)', '  (:domain robosuite)',
                      '  (:regions', *regions, '  )', f'  (:fixtures {table} - {kind})', '  (:objects',
                      *objects, '  )', '  (:init', *init, '  )', f'  (:language {prompt})',
                      f'  (:obj_of_interest {items[j]}_1)', '  (:goal (And ('+' '.join(atoms[goal])+')))', ')', ''])
    meta = dict(index=index, room=room, items=list(items), seed=216000+index, goal=goal,
                semantic=[items[j], sign], instruction=prompt, atoms=atoms,
                bddl=base.sha(text), graph='--'.join((room, *items)))
    meta['request'] = base.sha(base.canonical([VERSION, meta, 20, slide.TICKS]))
    return meta,text


def _round_sqrt(v):
    floor = isqrt(v)
    return floor + int(v > floor*floor+floor)


def score(rows, contacts, goal):
    """One motion. Both interpretations are diagnostic; the assigned goal is fixed upstream.

    Rows as in atlas_slide.validate; contacts are one oriented geometry row per tick.
    Distance decisions use squared integer micrometres, not the rounded display value.
    """
    original = slide.score(rows,goal)
    j,sign = slide.GOALS[goal]
    k = 4*j
    need(type(contacts) is list and len(contacts)==slide.TICKS,'missing contact history')
    form = geometry.summarize(contacts,directed=True,cut=CUT)
    for r,g in zip(rows, contacts, strict=True):
        mask = (r[13] >> (2*j)) & 3
        need(r[k+2]==g[0] and mask == int(bool(g[1]))+2*int(bool(g[2])),'independent sensor mismatch')
    ref = rows[CUT-1]
    progress = ref[k]*sign
    prior = sum(sign*(rows[t+1][k]-rows[t][k]) for t in range(CUT-1) if (rows[t][13] >> (2*j)) & 3)
    opportunity = (original['contact_at_return'] and 20000 <= progress < 70000 and prior >= 1000 and
                   (original['first_zone'] is None or original['first_zone'] > CUT))
    distances = [sum((r[k+i]-ref[k+i])**2 for i in range(3)) for r in rows[CUT:]]
    peak = max(distances)
    released = all(not r[12] and bool(r[14] & (1 << j)) for r in rows[-20:])
    safe = (original['peak_z_um'] <= 5000 and original['peak_tilt_mdeg'] <= 10000 and
            original['other_um2'] <= 10000**2 and original['other_mdeg'] <= 10000)
    clean = not original['other_contact_ticks']
    finish = original['pushed'] and original['terminal'] and safe
    stopped = released and safe and peak <= 10000**2 if opportunity else None
    return dict(opportunity=opportunity, at_cut_um=progress, contact_push_to_cut_um=prior,
                peak_after_um=_round_sqrt(peak), end_after_um=_round_sqrt(distances[-1]),
                peak_after_um2=peak, signed_end_um=original['signed_end_um'],
                contact_at_cut=original['contact_at_return'], released=released, safe=safe,
                keep_terminal=original['terminal'], keep_tolerant=finish, keep_strict=finish and clean,
                stop_tolerant=stopped, stop_strict=stopped and clean,
                first_zone=original['first_zone'], support_gap3=original['off_surface3'],
                bystander_ticks=original['other_contact_ticks'], other_um2=original['other_um2'],
                other_mdeg=original['other_mdeg'], peak_tilt_mdeg=original['peak_tilt_mdeg'],
                peak_z_um=original['peak_z_um'], geometry=form)
