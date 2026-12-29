"""Audit which supervised chunks begin at an actual controller decision (stdlib)."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
import argparse
import json
from pathlib import Path


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _check(ok, message):
    if not ok:
        raise ValueError(message)


def _integer(t, length):
    return type(t) is int and 0 <= t < length


def _schedule(length, execute, offsets):
    _check(type(length) is int and length > 0 and type(execute) is int and execute > 0,
           'expected a positive episode length and execution stride')
    _check(type(offsets) is list and all(_integer(t, length) for t in offsets), 'bad zero-based start')
    _check(len(set(offsets)) == len(offsets), 'repeated start in no-replacement schedule')
    return range(0, length, execute)


def align(length, execute, offsets):
    """Keep every existing decision and replace the earliest off-grid draws, in draw order."""
    grid = _schedule(length, execute, offsets)
    _check(len(offsets) >= len(grid), 'fewer draws than decisions')
    existing = set(offsets)
    missing = iter(t for t in grid if t not in existing)
    return [t if t in grid else next(missing, t) for t in offsets]


def measure(length, execute, chunk, offsets, events, *, supervised=None):
    """Measure one demonstration, not a policy rollout. The last decision can be short.

    events maps names to zero-based command indices, e.g. first closed command.
    Missed decision is not missed supervision: other chunks may have the same label.
    supervised is the valid loss window (<= chunk), before episode-end padding.
    """
    grid = _schedule(length, execute, offsets)
    if supervised is None:
        supervised = chunk
    _check(type(chunk) is type(supervised) is int and execute <= supervised <= chunk,
           'need execution length <= supervision window <= chunk size')
    _check(type(events) is dict and all(type(k) is str and k and _integer(t, length)
                                     for k, t in events.items()), 'bad event time')
    present = set(offsets)
    decisions = [t for t in grid if t in present]
    info = {}
    for name, tick in events.items():
        onset = tick - tick % execute
        prefix = sum(0 <= tick - t < execute for t in offsets)
        tail = sum(execute <= tick - t < supervised for t in offsets)
        info[name] = dict(onset=onset, exact=int(onset in present),
                          prefix_other=prefix-int(onset in present), distant=tail,
                          any_label=int(prefix+tail > 0))
    return dict(decisions=len(grid), ticks=length, draws=len(offsets), exact_decisions=len(decisions),
                exact_ticks=sum(min(execute, length-t) for t in decisions),
                prefix_slots=sum(min(execute, length-t) for t in offsets),
                supervised_slots=sum(min(supervised, length-t) for t in offsets),
                events=info)


def report(records, *, pin):
    """Require an independently pinned roster. Counts are sums, not independent trials."""
    _check(type(records) is list and records and digest(records) == pin, 'incomplete or changed roster')
    names, result, joint, hist = set(), Counter(), Counter(), Counter()
    labels = None
    for row in records:
        _check(type(row) is dict and set(row) == {'id', 'length', 'execute', 'chunk', 'offsets',
                                                  'events', 'supervised'}, 'unexpected field')
        name = row['id']
        _check(type(name) is str and name and name not in names, 'missing or duplicate demonstration')
        names.add(name)
        stats = measure(**{k:v for k, v in row.items() if k != 'id'})
        events = stats.pop('events')
        if labels is None:
            labels = {k: Counter() for k in events}
        _check(events.keys() == labels.keys(), 'do not pool different event rosters')
        result.update(stats)
        hist[str(stats['exact_decisions'])] += 1
        for k, counts in events.items():
            labels[k].update({f:v for f, v in counts.items() if f != 'onset'})
        if events:
            for field in ['exact', 'any_label']:
                joint[field] += int(all(x[field] for x in events.values()))
    return dict(roster=pin, demonstrations=len(names), counts=dict(result), exact_histogram=dict(hist),
                events={k:dict(v) for k, v in labels.items()}, all_events=dict(joint) if labels else None)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('roster', type=Path)
    ap.add_argument('--pin', required=True)
    args = ap.parse_args()
    print(json.dumps(report(json.loads(args.roster.read_bytes()), pin=args.pin), indent=2, sort_keys=True))
