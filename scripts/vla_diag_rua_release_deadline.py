"""Charge a shared decision latency to an archived pair. No simulation or inference.

Only use with precommitted, fixed 20 Hz control continuations. The two branches
share a prefix and a measurement; a late answer does not get extra physics ticks.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

TICK_NS = 50_000_000
WIDTH = 28
MODES = ('lockstep', 'quarter', 'full')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def schedule(ticks, handoff, roundtrip_ns, mode):
    require(type(ticks) is int and type(handoff) is int and 0 < handoff < ticks <= 100000,
            'invalid horizon or handoff')
    require(type(roundtrip_ns) is int and 0 < roundtrip_ns < 2**63 and mode in MODES, 'invalid wait')
    unit = TICK_NS * (4 if mode == 'quarter' else 1)
    due = 0 if mode == 'lockstep' else (roundtrip_ns + unit - 1) // unit
    holds = min(ticks-handoff, due)
    return dict(mode=mode, handoff=handoff, roundtrip_ns=roundtrip_ns, required=due, charged=holds,
                remaining=ticks-handoff-holds, first_response=handoff+holds+1 if handoff+holds < ticks else None)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def validate(tape):
    require(type(tape) is bytes and 0 < len(tape) <= WIDTH*100000 and len(tape)%WIDTH == 0, 'bad tape')
    require(all(-1 <= value <= 1 for value, in struct.iter_unpack('<f', tape)), 'expected finite normalized OSC')


def apply(tape, handoff, roundtrip_ns, mode):
    validate(tape)
    w = schedule(len(tape)//WIDTH, handoff, roundtrip_ns, mode)
    k = handoff*WIDTH
    hold = bytes(24) + tape[k-4:k]
    return tape[:k] + hold*w['charged'] + tape[k:k+WIDTH*w['remaining']]


def pair(left, right, handoff, roundtrip_ns, mode, *, received=None):
    """Compare separate reception tapes if supplied; otherwise return an unverified preview."""
    validate(left)
    validate(right)
    require(len(left) == len(right), 'unequal horizons')
    ticks = len(left)//WIDTH
    row = schedule(ticks, handoff, roundtrip_ns, mode)
    require(left[:handoff*WIDTH] == right[:handoff*WIDTH] and left != right, 'invalid counterfactual pair')
    def first(a, b):
        return next((i//WIDTH + 1 for i in range(0, len(a), WIDTH) if a[i:i+WIDTH] != b[i:i+WIDTH]), None)
    before = first(left, right)
    if received is None:
        actual = [apply(x, handoff, roundtrip_ns, mode) for x in (left, right)]
    else:
        require(type(received) in (tuple, list) and len(received)==2, 'need two separate receipts')
        actual = received
    for x, y in zip((left,right), actual, strict=True):
        validate(y)
        require(len(y) == len(x), 'budget changed')
        grip = x[handoff*WIDTH-4:handoff*WIDTH]
        for t in range(ticks):
            if handoff <= t < handoff + row['charged']:
                command = bytes(24) + grip
            else:
                origin = t if t < handoff else t-row['charged']
                command = x[origin*WIDTH:(origin+1)*WIDTH]
            require(y[t*WIDTH:(t+1)*WIDTH] == command, f'wrong command at tick {t+1}')
    after = first(*actual)
    expected = before + row['charged']
    require(after == (expected if expected <= ticks else None), 'first difference outside schedule')
    return dict(**row, ticks=ticks, preview=received is None, first_original_difference=before,
                first_difference=after, distinct_tapes=1 + int(after is not None),
                source=[sha(left),sha(right)], delivered=[sha(x) for x in actual])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('original', type=Path, nargs=2, help='raw, row-major [ticks,7] little-endian float32 tapes')
    parser.add_argument('--received', type=Path, nargs=2, help='separate, actual recordings in the same order')
    parser.add_argument('--handoff', type=int, required=True, help='number of completed ticks before the decision')
    parser.add_argument('--roundtrip-ns', type=int, required=True)
    parser.add_argument('--mode', choices=MODES, required=True)
    args = parser.parse_args()
    def load(path):
        require(path.is_file() and path.stat().st_size <= WIDTH*100000, 'invalid tape file')
        return path.read_bytes()
    print(json.dumps(pair(*map(load,args.original), args.handoff, args.roundtrip_ns, args.mode,
                          received=list(map(load,args.received)) if args.received else None), sort_keys=True))
