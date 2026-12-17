"""Post hoc decomposition of the fixed 015 terminal predicate, using public events."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from score15 import report

HERE = Path(__file__).resolve().parent
GROUPS = ('inside', 'not_always_inside')
CONTACT = ('clear', 'target', 'other_only')


def inspect_window(trace, h):
    assert h in (8, 10) and len(trace) == 235
    assert all(x < 64 and (not x & 3 or x & 4) for x in trace)
    # Characters start at t = H + 1. first counts the step completing 10 frames.
    clean = ''.join('1' if x & 12 == 8 else '0' for x in trace[h:])
    start = clean.find('1' * 10)
    first = start + 10 if start >= 0 else None
    window = trace[-10:]
    location = GROUPS[0] if all(x & 8 for x in window) else GROUPS[1]
    if any(x & 3 for x in window):
        contact = 'target'
    elif any(x & 4 for x in window):
        contact = 'other_only'
    else:
        contact = 'clear'
    end = (location, contact) == ('inside', 'clear')
    assert end == clean.endswith('1' * 10)
    lost = first is not None and not end
    # The first step following first placement is at zero-based index h + first.
    failed_inside = lost and any(not x & 8 for x in trace[h+first:])
    return first, end, lost, location + '_' + contact, failed_inside


def scan(root):
    with (root / 'conditions.csv').open(encoding='utf8', newline='') as f:
        rows = list(csv.DictReader(f))
    expected = {(r['model'], r['task'], r['init'], r['cell'], r['arm']): r for r in rows}
    assert len(expected) == len(rows) == (24 if root.name == 'dev' else 288)
    for path in sorted(root.glob('*.json')):
        model, task, init = path.stem.split('-')
        for row in json.loads(path.read_bytes())['rows']:
            for arm in 'ABC':
                ref = expected.pop((model, task, init, row['cell'], arm))
                trace = bytes.fromhex(row['paths'][arm]['events'])
                first, end, lost, label, failed = inspect_window(trace, row['h'])
                assert ref['placed_first'] == (str(first) if first else '')
                assert ref['placed_end'] == str(int(end))
                yield model, arm, lost, label, failed
    assert not expected


def summarize(data):
    for model in ('smol', 'oft'):
        for arm in 'ABC':
            for subset in ('all', 'stable_lost'):
                group = [(label, failed) for m, a, lost, label, failed in data
                         if m == model and a == arm and (subset == 'all' or lost)]
                counts = Counter(label for label, _ in group)
                cells = {g+'_'+c: counts[g+'_'+c] for g in GROUPS for c in CONTACT}
                assert sum(cells.values()) == len(group)
                later = ''
                if subset == 'stable_lost':
                    later = sum(flag for _, flag in group)
                    assert not cells['inside_clear'] and later >= sum(
                        n for label, n in counts.items() if label.startswith('not_always_inside'))
                yield dict(model=model, arm=arm, subset=subset, n=len(group), **cells,
                           outside_after_first=later)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Do not use -O')
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev', 'diagnostic'])
    p.add_argument('--write', action='store_true')
    args = p.parse_args()
    root = HERE / args.stage
    data = list(scan(root))
    content = report(summarize(data))
    path = root / 'terminal.csv'
    if args.write:
        path.write_bytes(content.encode())
    else:
        assert path.read_text(encoding='utf8') == content
    print('Terminal audit passed:', args.stage, len(data), 'trajectories')
