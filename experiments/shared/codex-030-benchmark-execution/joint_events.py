"""Ordered per-episode features for 007-style basket events. No simulation or model code."""
from collections import Counter
from itertools import groupby
import hashlib
import json
import math

CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
TOUCH, HELD, LIFT, CARRY, INSIDE, FREE = 2, 4, 8, 16, 32, 64
OTHER_HELD, ANY_TOUCH = 1 << 14, 1 << 15


def need(ok, why):
    if not ok:
        raise ValueError(why)


def decode(runs, horizon):
    need(type(horizon) is int and 10 <= horizon <= 365, 'unexpected length')
    frames = []
    for length, bits in runs:
        need(type(length) is int and 0 < length <= horizon - len(frames), 'run length')
        need(type(bits) is int and 0 <= bits < 65536, 'event word')
        need(not frames or frames[-1] != bits, 'not canonical RLE')
        frames.extend([bits] * length)
    need(len(frames) == horizon, 'missing frames')
    for t, word in enumerate(frames):
        contact = bool(word & ANY_TOUCH)
        need(contact or not word & OTHER_HELD, 'outside grasp without contact')
        for shift in (0, 7):
            x = (word >> shift) & 127
            need(not x & TOUCH or contact, 'touch without contact')
            need(bool(x & FREE) == (bool(x & INSIDE) and not contact), 'inconsistent release')
            need(not x & CARRY or x & LIFT, 'carry without lift')
            need(not x & LIFT or x & HELD, 'lift without grasp')
            if x & HELD:
                need(t >= 2 and all(v & (TOUCH << shift) for v in frames[t-2:t+1]), 'unstable grasp')
    return frames


def confirm_drop(frames, shift, checkpoints):
    need(len(frames) == 365 and shift in (0, 7), 'drop trace shape')
    for t in (36, 110, 130):
        groups = [[len(list(g)), key] for key, g in groupby(frames[:t])]
        h = hashlib.sha256(json.dumps(groups).encode()).hexdigest()
        need(checkpoints[str(t)]['events'] == h, 'prefix events')
    z0, z1 = [checkpoints[str(t)]['height'] for t in (110, 130)]
    need(math.isfinite(z0) and math.isfinite(z1) and z0 - z1 >= .05, 'unconfirmed fall')
    need(frames[109] & (LIFT << shift), 'no pre-drop lifted grasp')
    need(not any(x & (INSIDE | (INSIDE << 7)) for x in frames[110:130]), 'inside during drop')
    need(not any(x & (TOUCH << shift) for x in frames[125:130]), 'not detached')


def trace(runs, cell, *, horizon, drop_checkpoints=None):
    """Timestamps start at 1 after handoff. An unavailable trace is not a failure."""
    need(cell in CELLS, 'unknown cell')
    if runs is None:
        return {'status': 'unobserved'}
    shift = 7 if cell.endswith('B') else 0
    frames = decode(runs, horizon)
    drop = drop_checkpoints is not None
    if drop:
        confirm_drop(frames, shift, drop_checkpoints)
        frames = frames[130:]
    else:
        need(horizon <= 280, 'drop prefix must be verified and excluded')
    values = [(v >> shift) & 127 for v in frames]
    selection, when = 'none', None
    for t, word in enumerate(frames, 1):
        grip = word & (HELD | (HELD << 7) | OTHER_HELD)
        if grip:
            selection = {HELD << shift: 'target', HELD << (7-shift): 'partner'}.get(grip, 'other')
            when = t
            break
    times = {name: next((t for t, x in enumerate(values, 1) if x & flag), None)
             for name, flag in [('touch', TOUCH), ('held', HELD), ('lift', LIFT), ('carry', CARRY),
                                ('inside', INSIDE), ('free_in', FREE)]}
    # A new stable target grasp starts a new attempt. Never splice an old carry
    # to a later release from a different stable target grasp.
    held_last = carried = False
    clear_run = carried_clear_run = 0
    times.update(clear_after_carry=None, first_strict=None)
    for t, x in enumerate(values, 1):
        held = bool(x & HELD)
        if held and not held_last:
            carried = False
        carried |= bool(x & CARRY)
        held_last = held
        clear_run = clear_run + 1 if x & FREE else 0
        carried_clear_run = carried_clear_run + 1 if carried and x & FREE else 0
        if carried_clear_run and times['clear_after_carry'] is None:
            times['clear_after_carry'] = t
        if clear_run == 10 and times['first_strict'] is None:
            times['first_strict'] = t
    strict = clear_run >= 10
    entered = all(x & INSIDE for x in values[-10:])
    if strict:
        phase = 'strict'
    else:
        phase = next((f'no_{k}' for k in ('touch', 'held', 'lift', 'carry', 'clear_after_carry')
                      if times[k] is None), 'clear_not_maintained')
    return dict(status='observed', confirmed_drop=drop, first=selection, first_step=when,
                times=times, strict=strict, phase=phase, chain_strict=carried_clear_run >= 10,
                lost_strict=not strict and times['first_strict'] is not None,
                inside_last10_with_contact=bool(entered and not strict))


def summarize(rows):
    seen = [r for r in rows if r['status'] == 'observed']
    need(all(r['status'] in ('observed', 'unobserved') for r in rows), 'unknown coverage')
    need(len({r['confirmed_drop'] for r in seen}) <= 1, 'do not pool different handoffs')
    report = dict(n=len(rows), observed=len(seen), missing=len(rows)-len(seen))
    if not seen:
        return dict(report, status='unobserved')
    transitions = {}
    at_risk = seen
    for step in ('touch', 'held', 'lift', 'carry', 'clear_after_carry', 'chain_strict'):
        reached = [r for r in at_risk if (r['chain_strict'] if step == 'chain_strict' else r['times'][step] is not None)]
        transitions[step] = dict(k=len(reached), n=len(at_risk),
                                 rate=round(len(reached)/len(at_risk), 6) if at_risk else None)
        at_risk = reached
    report.update(status='observed', strict=sum(r['strict'] for r in seen), chain=transitions,
                  first_by_phase={k: dict(sorted(Counter(r['phase'] for r in seen if r['first'] == k).items()))
                                  for k in ('target', 'partner', 'other', 'none')},
                  strict_outside_chain=sum(r['strict'] and not r['chain_strict'] for r in seen),
                  partner_first_then_strict=sum(r['first'] == 'partner' and r['strict'] for r in seen),
                  lost_strict=sum(r['lost_strict'] for r in seen),
                  inside_last10_with_contact=sum(r['inside_last10_with_contact'] for r in seen))
    if seen[0]['confirmed_drop']:
        regrip = [r for r in seen if r['times']['held'] is not None]
        relift = [r for r in regrip if r['times']['lift'] is not None]
        report['recovery'] = dict(confirmed=len(seen), regrasp=len(regrip), regrasp_relift=len(relift),
                                  regrasp_relift_strict=sum(r['strict'] for r in relift))
    return report
