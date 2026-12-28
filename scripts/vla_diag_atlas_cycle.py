"""Evaluate one Atlas stove round trip from trusted observations. No simulator or policy access."""
import argparse
import json
import math
from pathlib import Path

HALF = 280
HORIZON = 2*HALF
VERSION = 'atlas-stove-cycle-v1'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def state(q):
    """Native predicates have a dead band, including exactly zero radians."""
    require(type(q) in (float, int) and math.isfinite(q), 'invalid dial angle')
    return '1' if q >= .5 else '0' if q < 0 else '-'


def segment(truth, contacts, target):
    start = truth.find(target*3)
    touch = next((i for i, c in enumerate(contacts) if int(c) & 1), None)
    operated = start >= 0 and touch is not None and touch <= start
    end = truth.endswith(target*10)
    clear = contacts.endswith('0'*10)
    return dict(target=target, first_three=start+3 if start >= 0 else None,
                first_touch=None if touch is None else touch+1, touch_by_onset=operated,
                terminal=end, clear=clear, verified=operated and end and clear)


def score(initial, events):
    """Segment times are one-based, relative to each half. No credit from a lease or declaration."""
    require(type(initial) is str and initial in ('0', '1'), 'expected an off or on start')
    require(type(events) is dict and set(events)=={'truth', 'contacts', 'max_mm', 'max_deg'}, 'event fields')
    t, c = events['truth'], events['contacts']
    for tape, alphabet in ((t,'01-'), (c,'01234567')):
        require(type(tape) is str and len(tape)==HORIZON and set(tape)<=set(alphabet), 'invalid trace')
    mm, deg = events['max_mm'], events['max_deg']
    require(all(type(x) in (float,int) and math.isfinite(x) and x >= 0 for x in (mm,deg)) and deg<=180,
            'invalid collateral motion')
    other = sum(bool(int(x) & 2) for x in c)
    minimal = other<=2 and mm<=10 and deg<=10
    toggle = '1' if initial=='0' else '0'
    first = segment(t[:HALF], c[:HALF], toggle)
    second = segment(t[HALF:], c[HALF:], initial)
    held = first['verified'] and set(t[first['first_three']-3:])=={toggle} and second['clear']
    verified = first['verified'] and second['verified'] and minimal
    return dict(first=first, second=second, bystander_ticks=other, minimal=minimal,
                no_switch=toggle not in t, held_toggle=held, endpoint=second['terminal'],
                endpoint_without_cycle=second['terminal'] and not verified, strict_cycle=verified)


def qualify(initial, branches):
    """A positive witness plus matched negative controls. Not a score for an agent."""
    require(type(branches) is dict and set(branches)=={'passive','once','cycle'}, 'missing physical control')
    a, b = branches['once'], branches['cycle']
    results = {k:score(initial,v) for k,v in branches.items()}
    require(all(a[k][:HALF]==b[k][:HALF] for k in ('truth','contacts')), 'unmatched toggle history')
    gates = dict(passive=results['passive']['no_switch'], once=results['once']['held_toggle'],
                 cycle=results['cycle']['strict_cycle'], collateral=all(r['minimal'] for r in results.values()))
    return dict(branches=results, gates=gates, eligible=all(gates.values()))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('initial', choices=['0','1'], help='0 = off, 1 = on')
    parser.add_argument('events', type=Path)
    parser.add_argument('--controls', action='store_true', help='expect passive/once/cycle instead of one trial')
    args = parser.parse_args()
    result = (qualify if args.controls else score)(args.initial, json.loads(args.events.read_bytes()))
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
