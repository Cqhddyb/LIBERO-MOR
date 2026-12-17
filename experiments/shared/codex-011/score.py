"""Rebuild E1 and E4 matched results using the public event logs only."""
import argparse
from collections import Counter
import csv
import hashlib
from itertools import groupby
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
TEN = HERE.parent / 'codex-010'
sys.path.insert(0, str(TEN))
from endpoint import classify
from report import CELLS, MODELS, PREV, read, summarize, target_bits, transitions, unpack


def flags(frames, cell):
    vals = target_bits(frames, cell)
    _, _, result = classify(vals)
    free = [(v & 34) == 32 for v in vals]
    first = next((i for i in range(10, len(vals)+1) if all(free[i-10:i])), None)
    result['lost_release'] = first is not None and not result['target_free_10']
    result.update({key: any(v & (1 << i) for v in vals)
                   for i, key in enumerate(['near', 'touch', 'held', 'lift', 'carry', 'inside'])})
    # First stable grasp across candidates and all other detected scene objects.
    grip = next((v for v in frames if v & (4 | (4 << 7) | 16384)), 0)
    result['first_target'] = (grip & (4 | (4 << 7) | 16384)) == (4 << (7 if cell.endswith('B') else 0))
    result['first_other'] = bool(grip) and not result['first_target']
    result['no_grasp'] = not grip
    return {k: int(v) for k, v in result.items()}


def verify(r, ctrl, branch, model):
    for key in ('cell', 'target', 'seed', 'initial', 'inputs'):
        assert r[key] == ctrl[key]
    assert r['branch'] == branch and 0 <= r['max_abs'] <= 1e-6
    cut = 36 if branch == 'approach' else 130
    assert cut == r['cut'] and len(bytes.fromhex(r['actions'])) == 32
    if model != 'oracle':
        assert r['tokens'] > 0 and r['block'] == (8 if model == 'oft' else 10)
    frames = unpack(r, 280 if cut == 36 else 365)
    prefix = min(110, cut)
    assert frames[:prefix] == unpack(ctrl, 235)[:prefix]
    points = r['checkpoints']
    assert set(points) == ({'36'} if cut == 36 else {'36', '110', '130'})
    for step, pt in points.items():
        runs = [[len(list(g)), v] for v, g in groupby(frames[:int(step)])]
        assert hashlib.sha256(json.dumps(runs).encode()).hexdigest() == pt['events']
        assert len(pt['inputs']) == 5
        for h in (*pt['inputs'], pt['state'], pt['prefix']):
            assert len(bytes.fromhex(h)) == 32
    if cut == 130:
        assert points['110'] == ctrl['checkpoints']['110']
    return frames


def gates(approach, hold, drop, witness, traces):
    cell = drop['cell']
    no_in = 32 | (32 << 7)
    handoff = approach['approach_xy'] <= .030 and .100 <= approach['approach_z'] <= .170
    handoff = handoff and not traces['approach'][35] & (no_in | 32768)
    vals = {b: target_bits(traces[b], cell) for b in ('hold', 'drop')}
    clean = not any(v & no_in for b in vals for v in traces[b][110:130])
    held = bool(vals['hold'][129] & 8) and hold['checkpoints']['130']['height'] >= .05
    fall = drop['checkpoints']['110']['height'] - drop['checkpoints']['130']['height']
    dropped = fall >= .05 and not any(v & 2 for v in vals['drop'][125:130])
    passed = witness['reference'] == 'pass'
    if passed:
        assert flags(traces['witness'][130:], cell)['clear_10']
    ok = clean and held and dropped
    return dict(approach_ok=int(handoff), outside=int(clean), hold_ok=int(held), drop_ok=int(dropped),
                pair_ok=int(ok), witness_ok=int(passed), witnessed_pair=int(ok and passed))


def aggregate(rows):
    out = {}
    for model in MODELS:
        cases = [r for r in rows if r['model'] == model]
        counts, by_cell, by_task = Counter(), {}, {}
        for r in cases:
            items = {key: value for key, value in r.items() if key not in ('task','init') and type(value) is int}
            counts.update(items)
            by_cell.setdefault(r['cell'], Counter()).update(items)
            by_task.setdefault(str(r['task']), Counter()).update(items)
        out[model] = dict(total=counts, by_cell=by_cell, by_task=by_task)
    return out


def evaluate(stage):
    groups = [(0, 0)] if stage == 'dev' else [(i, j) for i in range(3, 7) for j in range(3)]
    old, _ = summarize(TEN / stage, groups)
    assert old == read(TEN / f'{stage}.json')
    rows, expected = [], set()
    for i, j in groups:
        ctrl = read(TEN / stage / f'oracle-{i}-{j}-0.json')
        shared = {}
        for model in MODELS:
            stem = f'{model}-{i}-{j}'
            prior = [read(PREV / stage / (stem + '.json'))] + [
                read(TEN / stage / f'{stem}-{t}.json') for t in (110, 165)]
            new = {}
            for b in ('approach', 'hold', 'drop', 'witness'):
                name = 'oracle' if b == 'witness' else model
                branch = 'drop' if b == 'witness' else b
                filename = f'{name}-{i}-{j}-{branch}.json'
                expected.add(filename)
                g = read(HERE / stage / filename)
                assert g['task'] == ctrl['task'] and g['index'] == j and g['name'] == name
                assert [r['cell'] for r in g['rows']] == CELLS
                assert g['gpu'].endswith(('RTX 4090', 'RTX 5090'))
                assert g['policy'] == (None if name == 'oracle' else prior[0]['policy'])
                new[b] = g['rows']
            for k, cell in enumerate(CELLS):
                c = ctrl['rows'][k]
                case = {b: rs[k] for b, rs in new.items()}
                traces = {}
                for b, r in case.items():
                    traces[b] = verify(r, c, 'drop' if b == 'witness' else b,
                                       'oracle' if b == 'witness' else model)
                    for t, point in r['checkpoints'].items():
                        key = (cell, t, 'hold' if t == '130' and b == 'hold' else 'shared')
                        assert shared.setdefault(key, point) == point
                    for field in ('approach_xy', 'approach_z'):
                        assert r[field] == case['approach'][field]
                assert case['drop']['offset'] == case['witness']['offset']
                check = gates(**case, traces=traces)
                a, d = case['approach'], case['drop']
                row = dict(model=model, task=i, init=j, cell=cell, target=c['target'], n=1, **check,
                           approach_xy_mm=a['approach_xy']*1000, approach_z_mm=a['approach_z']*1000,
                           drop_offset_mm=d['offset']*1000, drop_height_mm=d['checkpoints']['130']['height']*1000,
                           fall_mm=(d['checkpoints']['110']['height']-d['checkpoints']['130']['height'])*1000)
                windows = {label: unpack(g['rows'][k], 280)[cut:]
                           for label, g, cut in zip(('e0', 'e2', 'e3'), prior, (0, 110, 165))}
                windows['e1'] = traces['approach'][36:]
                for b in ('hold', 'drop'):
                    windows[b] = traces[b][130:280]
                    windows[b+'_235'] = traces[b][130:]
                for label, seq in windows.items():
                    row.update({f'{label}_{key}': v for key, v in flags(seq, cell).items()})
                    row[label+'_release115'] = flags(seq[:115], cell)['target_free_10']
                for a, b in [('e0', 'e1'), ('e1', 'e2'), ('e2', 'e3'), ('hold', 'drop'), ('hold_235', 'drop_235')]:
                    for metric in ['target_free_10', 'release115'] if a.startswith('e') else ['target_free_10']:
                        changes = transitions(row[a+'_'+metric], row[b+'_'+metric])
                        row.update({f'{a}_{b}_{metric}_{key}': value for key, value in changes.items()})
                rows.append(row)
    assert expected == {p.name for p in (HERE / stage).glob('*.json')}
    return aggregate(rows), rows


def run(stage):
    summary, rows = evaluate(stage)
    for model in MODELS:
        totals = summary[model]['total']
        print(model, {k: v for k, v in totals.items() if k.endswith(('_ok', 'target_free_10', 'held'))})
    (HERE / f'{stage}.json').write_bytes((json.dumps(summary, indent=2)+'\n').encode())
    with (HERE / f'{stage}.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev', 'diagnostic'])
    run(p.parse_args().stage)
