"""Check 012 and linked 011 records, then build descriptive tables with Python 3.10+."""
import argparse
import csv
import io
import json
import math
from pathlib import Path
import re
from statistics import median

from protocol12 import BIASES, BRANCHES, EPS, FIELDS, LAGS, STEPS, block_metrics, groups

HERE = Path(__file__).resolve().parent
MODELS = ('smol', 'oft')
CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')


def hashes(values):
    assert all(re.fullmatch('[0-9a-f]{64}', h) for h in values)


def check_point(point, expected):
    assert all(point[k] == expected[k] for k in ('inputs', 'state', 'prefix'))
    assert len(point['old']) == len(point['inputs']) == len(FIELDS)
    hashes(point['old'])
    assert all(math.isfinite(x) and x >= 0 for x in point['lag'].values())
    b = point['branches']
    assert tuple(b) == BRANCHES and b['clean'] == b['repeat']
    assert b['plus']['changed'] != b['minus']['changed']
    for arm, s in b.items():
        changed = s['changed']
        hashes([s['sha'], *changed.values()])
        if arm in BIASES:
            assert set(changed) == {'2'} and changed['2'] != point['inputs'][2]
        else:
            assert changed == {str(i): point['old'][i] for i in LAGS.get(arm, ())
                               if point['inputs'][i] != point['old'][i]}
        if not changed:
            assert s['sha'] == b['clean']['sha']
        assert 0 <= s['max_abs'] <= 2.000002 and abs(s['mean_x']) <= 1.000001
        assert all(0 <= s[k] <= math.sqrt(3) * s['max_abs'] + 1e-12 for k in ('translation', 'rotation'))
        assert 0 <= s['grip'] <= s['max_abs'] and 0 <= s['switches'] <= 8
        if s['sha'] == b['clean']['sha']:
            assert s['max_abs'] == 0 and s['switches'] == 0 and s['mean_x'] == b['clean']['mean_x']


def read_record(path, name, j):
    doc = json.loads(path.read_bytes())
    assert doc['name'] == name and doc['index'] == j
    assert [r['cell'] for r in doc['rows']] == list(CELLS)
    return doc


def points(root, ref, stage):
    assert {p.stem for p in root.glob('*.json')} == {f'{m}-{i}-{j}' for i, j in groups(stage) for m in MODELS}
    table = []
    for i, j in groups(stage):
        key = f'{i}-{j}'
        gold = read_record(ref / f'oracle-{key}-drop.json', 'oracle', j)
        shared = {}
        for m in MODELS:
            doc = read_record(root / f'{m}-{key}.json', m, j)
            assert doc['task'] == gold['task']
            earlier = {t: read_record(ref / f'{m}-{key}-{a}.json', m, j) for t, a in [(36,'approach'), (130,'drop')]}
            assert all(d['task'] == doc['task'] and d['policy'] == doc['policy'] for d in earlier.values())
            for n, row in enumerate(doc['rows']):
                refrow = gold['rows'][n]
                assert all(row[k] == refrow[k] for k in ('cell', 'target', 'seed', 'initial', 'inputs'))
                assert row['seed'] == 60100 + i*100 + j and 0 <= row['max_abs'] <= 1e-6
                assert tuple(row['checkpoints']) == tuple(map(str, STEPS))
                for t in STEPS:
                    point = row['checkpoints'][str(t)]
                    check_point(point, refrow['checkpoints'][str(t)])
                    if t == 130:
                        assert point['old'] == row['checkpoints']['110']['inputs']
                    assert point['tokens'] == earlier[36]['rows'][n]['tokens'] > 0
                    if t in earlier:
                        assert point['matched_suffix'] == earlier[t]['rows'][n]['actions']
                    same_inputs = (point['old'], point['lag'], [s['changed'] for s in point['branches'].values()])
                    assert shared.setdefault((n, t), same_inputs) == same_inputs
                    table.append((m, i, j, row['cell'], t, point))
    return table


def verify_archives(root, ref, table):
    import numpy as np
    for m, i, j, cell, t, point in table:
        stem = f'{m}-{i}-{j}'
        with np.load(root / f'{stem}.npz', allow_pickle=False) as data:
            a = data[cell]
        assert a.shape == (3, 8, 8, 7)
        blocks = a[STEPS.index(t)]
        for arm, block in zip(BRANCHES, blocks, strict=True):
            for k, v in block_metrics(block, blocks[0]).items():
                assert v == point['branches'][arm][k]
        if t in (36, 130):
            arm = 'approach' if t == 36 else 'drop'
            with np.load(ref / f'{stem}-{arm}.npz', allow_pickle=False) as old:
                tail = old[cell][t:].astype(np.float32)
            import hashlib
            assert hashlib.sha256(tail.tobytes()).hexdigest() == point['matched_suffix']
            assert tail[:8].tobytes() == blocks[0].tobytes()


def response_rows(table):
    for m in MODELS:
        for t in (*STEPS, 'all'):
            batch = [p['branches'] for model, _, _, _, step, p in table if model == m and t in (step, 'all')]
            for arm in BRANCHES[1:]:
                scores = [b[arm] for b in batch]
                yield dict(model=m, step=t, branch=arm, n=len(scores),
                           input_changed=sum(bool(s['changed']) for s in scores),
                           action_changed=sum(s['max_abs'] > EPS for s in scores),
                           **{k+'_median': median(s[k] for s in scores) for k in ('translation','rotation','grip')},
                           switch_blocks=sum(s['switches'] > 0 for s in scores),
                           switch_steps=sum(s['switches'] for s in scores))


def direction_rows(table):
    for m in MODELS:
        for task in ['all', *sorted({r[1] for r in table})]:
            for t in (*STEPS, 'all'):
                batches = [p['branches'] for model, i, _, _, step, p in table
                           if model == m and task in (i, 'all') and t in (step, 'all')]
                delta = [b['minus']['mean_x'] - b['plus']['mean_x'] for b in batches]
                yield dict(model=m, task=task, step=t, n=len(delta), positive=sum(d > EPS for d in delta),
                           negative=sum(d < -EPS for d in delta), near_zero=sum(abs(d) <= EPS for d in delta),
                           median=median(delta))


def magnitude_rows(table):
    for t in STEPS:
        entries = [p['lag'] for m, _, _, _, step, p in table if m == MODELS[0] and step == t]
        for field in entries[0]:
            values = [e[field] for e in entries]
            yield dict(step=t, field=field, n=len(entries), minimum=min(values), median=median(values), maximum=max(values))


def report(rows):
    stream = io.StringIO()
    rows = list(rows)
    writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def main():
    if not __debug__:
        raise RuntimeError('Use Python without -O')
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev','diagnostic'])
    p.add_argument('--root', type=Path, default=HERE)
    p.add_argument('--ref', type=Path, default=HERE.parent / 'codex-011')
    p.add_argument('--archives', action='store_true', help='also re-score private NPZs')
    p.add_argument('--write', action='store_true', help='write CSVs instead of checking them')
    args = p.parse_args()
    root, ref = args.root / args.stage, args.ref / args.stage
    table = points(root, ref, args.stage)
    if args.archives:
        verify_archives(root, ref, table)
    for stem, build in [('response',response_rows), ('direction',direction_rows), ('lag',magnitude_rows)]:
        path = root / (stem + '.csv')
        content = report(build(table))
        if args.write:
            path.write_bytes(content.encode())
        else:
            assert path.read_text(encoding='utf-8') == content, path
    print(args.stage, 'points:', len(table), 'blocks:', len(table)*len(BRANCHES),
          'matched 011:', sum('matched_suffix' in r[-1] for r in table), 'archives:', args.archives)


if __name__ == '__main__':
    main()
