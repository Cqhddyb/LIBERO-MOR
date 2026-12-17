"""Verify CPU terminal masks against the original event traces; count disjoint contact sets."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from score15 import report
from terminal15 import inspect_window

HERE = Path(__file__).resolve().parent
LABELS = ('none', 'target', 'basket', 'target_basket', 'other', 'target_other',
          'basket_other', 'target_basket_other')


def classify(target, masks, trace):
    assert len(masks) == 10 and len(trace) == 235 and target != 'basket_1'
    touched = set()
    for mask, step in zip(masks, trace[-10:], strict=True):
        assert all(re.fullmatch('[a-z0-9_]+', name) and type(v) is int and v in (1, 2, 3)
                   for name, v in mask.items())
        assert bool(mask) == bool(step & 4) and mask.get(target, 0) == step & 3
        touched.update(mask)
    code = int(target in touched) + 2 * ('basket_1' in touched)
    if touched - {target, 'basket_1'}:
        code += 4
    return LABELS[code]


def read_rows(root):
    expected = set((root / 'audit.txt').read_text().splitlines())
    assert len(expected) == (8 if root.name == 'dev' else 96)
    for line in (root / 'contacts.jsonl').read_bytes().splitlines():
        rec = json.loads(line)
        stem, cell, sha = (rec[k] for k in ('stem', 'cell', 'sha'))
        expected.remove(f'{stem} {cell} {sha}')
        raw = (root / (stem + '.json')).read_bytes()
        assert sha == hashlib.sha256(raw).hexdigest()
        source = json.loads(raw)
        row, = [r for r in source['rows'] if r['cell'] == cell]
        assert rec['target'] == row['target'] and tuple(rec['masks']) == tuple('ABC')
        for arm, masks in rec['masks'].items():
            trace = bytes.fromhex(row['paths'][arm]['events'])
            label = classify(rec['target'], masks, trace)
            _, _, lost, _, outside = inspect_window(trace, row['h'])
            yield source['name'], arm, lost, outside, label
    assert not expected


def summarize(data):
    for model in ('smol', 'oft'):
        for arm in 'ABC':
            for subset in ('all', 'stable_lost', 'stable_lost_inside', 'stable_lost_outside'):
                hits = Counter()
                for m, a, lost, outside, label in data:
                    if m != model or a != arm:
                        continue
                    if subset == 'all' or (lost and subset in (
                            'stable_lost', 'stable_lost_outside' if outside else 'stable_lost_inside')):
                        hits[label] += 1
                assert set(hits) <= set(LABELS)
                yield dict(model=model, arm=arm, subset=subset, n=sum(hits.values()),
                           **{k: hits[k] for k in LABELS})


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Do not use -O')
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev', 'diagnostic'])
    p.add_argument('--write', action='store_true')
    args = p.parse_args()
    root = HERE / args.stage
    data = list(read_rows(root))
    content = report(summarize(data))
    path = root / 'contacts.csv'
    if args.write:
        path.write_bytes(content.encode())
    else:
        assert path.read_text(encoding='utf8') == content
    print('Contact audit passed:', args.stage, len(data), 'trajectories')
