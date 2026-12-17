"""Cross-check the 18 replay records against the endpoint table and original event bits."""
from collections import Counter
import csv

from report import HERE, read, unpack


def main():
    with (HERE / 'endpoint.csv').open(encoding='utf-8') as f:
        cases = {(r['model'], int(r['task']), int(r['init']), r['cell']): r['category']
                 for r in csv.DictReader(f) if r['stage'] == 'e3' and r['category'] != 'stable'}
    assert len(cases) == 18
    totals = Counter()
    for i in range(3, 7):
        for row in read(HERE / 'replay' / f'task-{i}.json'):
            name, idx, cell = row['model'], row['init'], row['cell']
            assert row['task'] == i and cases.pop((name, i, idx, cell)) == row['category']
            assert set(row['checks']) == {'prefix','suffix','initial','state','inputs','events'}
            assert all(row['checks'].values())
            group = read(HERE / 'diagnostic' / f'{name}-{i}-{idx}-165.json')
            original, = (r for r in group['rows'] if r['cell'] == cell)
            assert original['target'] == row['target'] and len(row['frames']) == 10
            shift = 7 if cell.endswith('B') else 0
            counts = Counter()
            for t, (frame, bits) in enumerate(zip(row['frames'], unpack(original, 280)[-10:]), 271):
                assert frame['t'] == t and frame['inside'] and bits & (32 << shift)
                assert bool(frame['contacts']) == bool(bits & 32768)
                assert (row['target'] in frame['contacts']) == bool(bits & (2 << shift))
                counts.update(frame['contacts'])
            assert counts == row['counts'] and len(counts) == 1
            totals[name, next(iter(counts))] += 1
    assert not cases
    print(dict(totals))


if __name__ == '__main__':
    main()
