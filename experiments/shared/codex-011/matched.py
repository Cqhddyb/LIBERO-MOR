"""Secondary comparisons at matched autonomy budgets (011 step 03)."""
from collections import Counter
import csv
import json

from score import HERE, TEN, CELLS, MODELS, evaluate, flags, read, transitions, unpack


def window(row, branch, steps):
    stem = f"{row['model']}-{row['task']}-{row['init']}"
    if branch == 'e2':
        path, t, n = TEN / 'diagnostic' / f'{stem}-110.json', 110, 280
    else:
        path = HERE / 'diagnostic' / f'{stem}-{branch}.json'
        t, n = (36, 280) if branch == 'approach' else (130, 365)
    record = read(path)['rows'][CELLS.index(row['cell'])]
    assert record['cell'] == row['cell'] and record['cut'] == t and t + steps <= n
    return flags(unpack(record, n)[t:t+steps], row['cell'])


def matched(r):
    out = {k: r[k] for k in ('model', 'task', 'init', 'cell', 'target')}
    out.update(n=1, eligible=int(r['approach_ok'] and r['witnessed_pair']))
    for t in (150, 235):
        a = window(r, 'approach', t)
        h = window(r, 'hold', t)
        d = window(r, 'drop', t)
        for label, values in (('e1', a), ('hold', h), ('drop', d)):
            for key in ('held', 'lift', 'target_free_10'):
                out[f'{label}_{t}_{key}'] = values[key]
                if label != 'e1':
                    prefix = label if t == 150 else label + '_235'
                    assert r[f'{prefix}_{key}'] == values[key]
        x, y, z = (v['target_free_10'] for v in (a, h, d))
        out[f'e1_loss_without_grasp_{t}'] = int(x and not z and not d['held'])
        out[f'hold_loss_and_e1_failed_{t}'] = int(y and not z and not x)
        for label, left in [('e1', x), ('hold', y)]:
            out.update({f'{label}_to_drop_{t}_{k}': v for k, v in transitions(left, z).items()})
    e2 = window(r, 'e2', 150)['target_free_10']
    out['e2_150_target_free_10'] = e2
    out.update({f'e2_to_hold_150_{k}': v for k, v in transitions(e2, out['hold_150_target_free_10']).items()})
    for label in ('e1', 'hold', 'drop'):
        left, right = [out[f'{label}_{t}_target_free_10'] for t in (150, 235)]
        out.update({f'{label}_150_to_235_{k}': v for k, v in transitions(left, right).items()})
    return out


def count(rows):
    totals = Counter()
    for r in rows:
        totals.update({k: v for k, v in r.items() if k not in ('task', 'init') and type(v) is int})
    return totals


def run():
    totals, cases = evaluate('diagnostic')
    assert totals == read(HERE / 'diagnostic.json')
    rows = [matched(r) for r in cases]
    summary = {}
    for model in MODELS:
        group = [r for r in rows if r['model'] == model]
        summary[model] = dict(all=count(group), eligible=count([r for r in group if r['eligible']]),
                              witnessed_primary=count([r for r in cases if r['model'] == model and r['witnessed_pair']]))
        assert summary[model]['all']['n'] == 48
    (HERE / 'matched.json').write_bytes((json.dumps(summary, indent=2)+'\n').encode())
    with (HERE / 'matched.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    run()
