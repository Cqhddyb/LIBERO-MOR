"""Standard-library cross-check independent of the main event accumulator and paired scorer."""
import argparse
import csv
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def csv_rows(root,name):
    with (root / (name+'.csv')).open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def recompute(steps, h):
    # Derive each three / ten frame predicate from slices of the original bytes.
    contact = ''.join(str(x % 4) for x in steps)
    released_at = contact.find('000')
    released_at = released_at+3 if released_at >= 0 else len(steps)+1
    first = {}
    for i in range(h,len(steps)):
        held = i >= h+2 and contact[i-2:i+1] == '333'
        raised = steps[i] >= 32
        regrasp = held and released_at <= i-2
        placed = i >= h+9 and all((x & 12) == 8 for x in steps[i-9:i+1])
        current = dict(near=bool(steps[i] & 16),touch=contact[i]!='0',held=held,lift=held and raised,
                       regrasp=regrasp,relift=regrasp and raised,placed=placed)
        for k,hit in current.items():
            if hit and k not in first:
                first[k] = i-h+1
    return first,current


def selected(row, key, confirmed):
    if row['model'] != key[0]:
        return False
    subset = row['subset']
    if subset == 'all':
        return True
    if subset in ('confirmed', 'unresolved'):
        return confirmed[key] == (subset == 'confirmed')
    split, task = subset.split('_')
    assert split in ('task', 'omit')
    return (key[1] == int(task)) == (split == 'task')


def check_pairs(row, keys, values, event, mode, offset):
    def matches(k, arm):
        first, current = values[k, arm, offset]
        return event in first if mode == 'ever' else current[event]
    n = len(keys)
    yes = {a: {key for key in keys if matches(key, a)} for a in 'ABC'}
    b, c = yes['B'], yes['C']
    assert n == int(row['n'])
    for arm in 'ABC':
        assert len(yes[arm]) == int(row[arm])
    assert len(b - c) == int(row['B_only']) and len(c - b) == int(row['C_only'])
    assert len(b & c) == int(row['both']) and n - len(b | c) == int(row['neither'])
    assert row['net_pp'] == (str(round(100 * (len(b) - len(c)) / n, 3)) if n else '')


def verify(stage):
    root = HERE / stage
    conditions = csv_rows(root, 'conditions')
    idx = {(r['model'], int(r['task']), int(r['init']), r['cell'], r['arm']): r for r in conditions}
    assert len(idx) == len(conditions) == (24 if stage == 'dev' else 288)
    values, confirmed = {}, {}
    for path in sorted(root.glob('*.json')):
        model, task, init = path.stem.split('-')
        for row in json.loads(path.read_bytes())['rows']:
            key = (model, int(task), int(init), row['cell'])
            source = HERE.parent / 'codex-013' / stage / f"{path.stem}-{row['cell']}.json"
            override = json.loads(source.read_bytes())['checkpoints']['110']['arms']['open8']
            confirmed[key] = override['contacts'][5:8] == '000' and override['descent_mm'] >= 50
            h = row['h']
            for arm in 'ABC':
                csv_row = idx.pop((*key, arm))
                assert int(csv_row['confirmed']) == confirmed[key]
                trace = bytes.fromhex(row['paths'][arm]['events'])
                assert len(trace) == 235
                for offset in (40, 100, 200):
                    values[key, arm, str(offset)] = recompute(trace[:h+offset], h)
                first, end = values[key, arm, 'end'] = recompute(trace, h)
                for k in end:
                    assert str(first.get(k, '')) == csv_row[k+'_first'], (key, arm, k)
                    assert int(end[k]) == int(csv_row[k+'_end']), (key, arm, k)
    assert not idx
    for name in ('primary', 'events', 'timing'):
        for r in csv_rows(root, name):
            keys = [k for k in confirmed if selected(r, k, confirmed)]
            if name == 'primary':
                check_pairs(r, keys, values, 'placed', 'now', 'end')
            elif name == 'events':
                check_pairs(r, keys, values, r['event'], r['mode'], r['offset'])
            else:
                times = [values[k, r['arm'], 'end'][0].get(r['event']) for k in keys]
                hits = sorted(t for t in times if t is not None)
                n = len(hits)
                assert len(keys) == int(r['n']) and n == int(r['reached'])
                assert times.count(None) == int(r['unreached'])
                if n:
                    assert (hits[(n-1)//2] + hits[n//2])/2 == float(r['median_steps_if_reached'])
                else:
                    assert r['median_steps_if_reached'] == ''
    print('Independent check passed:', stage, len(conditions), 'trajectories')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('Do not use -O')
    p = argparse.ArgumentParser()
    p.add_argument('stage',choices=['dev','diagnostic'])
    verify(p.parse_args().stage)
