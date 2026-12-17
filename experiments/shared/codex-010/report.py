"""Reconstruct paired outcomes from the published events using the standard library."""
import argparse
from collections import Counter
import csv
import hashlib
from itertools import groupby
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / 'codex-007'
CELLS = ['original_A', 'original_B', 'swapped_A', 'swapped_B']
MODELS = ['smol', 'oft']


def read(path):
    return json.loads(path.read_bytes())


def unpack(r, size):
    assert all(type(n) is int and 0 < n <= size and type(bits) is int and 0 <= bits < 65536
               for n, bits in r['runs'])
    frames = [bits for n, bits in r['runs'] for _ in range(n)]
    assert len(frames) == size
    return frames


def target_bits(frames, cell):
    shift = 7 if cell.endswith('B') else 0
    values = [(v >> shift) & 127 for v in frames]
    for x, v in zip(values, frames):
        assert bool(x & 64) == (bool(x & 32) and not bool(v & 32768))
        if x & 16:
            assert x & 8
        if x & 8:
            assert x & 4 and x & 2
    return values


def stable(values):
    return len(values) >= 10 and all(v & 64 for v in values[-10:])


def verify_prefix(r, control, original, cut, seed):
    assert (r['cell'], r['target'], r['inputs'], r['initial'], r['seed']) == (
        original['cell'], original['target'], original['input_hashes'], original['handover_hash'], seed)
    assert r['cut'] == cut and 0 <= r['max_abs'] <= 1e-6 and original['seed'] == seed
    frames = unpack(r, 280 if cut else 235)
    ref = unpack(control, 235)
    assert frames[:cut or 235] == ref[:cut or 235]
    values = target_bits(frames, r['cell'])
    assert set(r['checkpoints']) == ({'110'} if cut == 110 else {'110','165'})
    for key, data in r['checkpoints'].items():
        t = int(key)
        runs = [[len(list(g)), val] for val, g in groupby(frames[:t])]
        assert hashlib.sha256(json.dumps(runs).encode()).hexdigest() == data['events']
        assert data == control['checkpoints'][key] and len(data['inputs']) == 5
        assert values[t-1] & 8 and data['height'] >= .05 and not frames[t-1] & (32 | (32 << 7))
        assert t != 165 or (data['xy'] <= .05 and values[t-1] & 16)
    if not cut:
        assert r['reference'] == 'pass' and stable(values)
        return
    suffix = values[cut:]
    tail = next((i for i, x in enumerate(reversed(suffix)) if not x & 64), len(suffix))
    entry = next((i for i, x in enumerate(suffix, 1) if x & 32), None)
    assert (tail, entry, stable(suffix), stable(suffix[:115])) == (r['tail'], r['first_in'], r['stable'], r['stable115'])
    return suffix


def transitions(a, b):
    return {'gain': int(not a and b), 'loss': int(a and not b),
            'both': int(a and b), 'neither': int(not a and not b)}


def summarize(root, groups):
    totals, index, expected = {}, [], set()
    with (HERE.parent / 'codex-004/physical_v1.csv').open(encoding='utf-8') as f:
        guide = {(r['source_task'], int(r['init_index']), r['cell']): r for r in csv.DictReader(f)}
    tasks = sorted({k[0] for k in guide})
    for name in MODELS:
        all_cases, by_cell, by_task = Counter(), {}, {}
        for task, idx in groups:
            def group(model, cut):
                filename = f'{model}-{task}-{idx}-{cut}.json'
                expected.add(filename)
                g = read(root / filename)
                assert g['name'] == model and g['index'] == idx and g['task'] == tasks[task]
                assert [r['cell'] for r in g['rows']] == CELLS
                assert g['gpu'].endswith(('RTX 4090','RTX 5090'))
                return g
            ctrl, e2, e3 = group('oracle', 0), group(name, 110), group(name, 165)
            original = read(PREV / root.name / f'{name}-{task}-{idx}.json')
            assert e2['policy'] == e3['policy'] == original['policy']
            if root.name == 'diagnostic':
                assert ctrl['device'] == e2['device'] == e3['device']
            assert [r['cell'] for r in original['rows']] == CELLS
            for c, r0, r2, r3 in zip(ctrl['rows'], original['rows'], e2['rows'], e3['rows']):
                cell = r0['cell']
                row = guide[tasks[task], idx, cell]
                assert row['split'] == root.name and row['target'] == r0['target']
                assert r0['source_task'] == tasks[task] and r0['init_index'] == idx
                seed = 60100 + 100*task + idx
                verify_prefix(c, c, r0, 0, seed)
                s2 = verify_prefix(r2, c, r0, 110, seed)
                s3 = verify_prefix(r3, c, r0, 165, seed)
                for r in (r2, r3):
                    assert r['tokens'] > 0 and r['block'] == (10 if name == 'smol' else 8)
                s0 = target_bits(unpack(r0, 280), cell)
                a, b, d = map(stable, (s0, s2, s3))
                assert a == r0['stable']
                early = any(all(not v & (2 | 32) for v in s2[i:i+3]) for i in range(8))
                regressed = stable(s2[:115]) and not b
                metrics = dict(n=1, e0=a, e2=b, e3=d, e2_115=stable(s2[:115]), e3_115=stable(s3[:115]),
                               e2_carry=any(v & 16 for v in s2), e2_in=any(v & 32 for v in s2),
                               e3_in=any(v & 32 for v in s3), e2_early_loss=early,
                               e2_late_gain=b and not stable(s2[:115]), e2_late_loss=regressed,
                               e2_late_loss_still_in=regressed and all(v & 32 for v in s2[-10:]))
                for pair, left, right in [('02', a, b), ('23', b, d), ('23_115', stable(s2[:115]), d)]:
                    metrics.update({f'pair{pair}_{k}': v for k, v in transitions(left, right).items()})
                all_cases.update(metrics)
                by_cell.setdefault(cell, Counter()).update(metrics)
                by_task.setdefault(row['A'], Counter()).update(metrics)
                index.append(dict(model=name, task=task, init=idx, cell=cell, target=row['target'],
                                  **{k: int(v) for k, v in metrics.items() if not k.startswith('pair')},
                                  e2_first_in=r2['first_in'], e3_first_in=r3['first_in']))
        totals[name] = dict(total=all_cases, by_cell=by_cell, by_task=by_task)
    assert {p.name for p in root.glob('*.json')} == expected
    return totals, index


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('stage', choices=['dev', 'diagnostic'])
    stage = p.parse_args().stage
    groups = [(0, 0)] if stage == 'dev' else [(i, j) for i in range(3, 7) for j in range(3)]
    summary, rows = summarize(HERE / stage, groups)
    for m in MODELS:
        print(m, dict(summary[m]['total']))
    (HERE / f'{stage}.json').write_bytes((json.dumps(summary, indent=2)+'\n').encode())
    with (HERE / f'{stage}.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
