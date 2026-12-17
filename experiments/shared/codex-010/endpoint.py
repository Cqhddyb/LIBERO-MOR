"""Exploratory endpoint sensitivity on the frozen 48 matched conditions."""
from collections import Counter
import csv
import json

from report import HERE, MODELS, PREV, read, stable, summarize, target_bits, unpack


def classify(values):
    tail = values[-10:]
    assert len(tail) == 10
    inside = all(v & 32 for v in tail)
    released = inside and not any(v & 2 for v in tail)
    clear = stable(tail)
    assert not clear or released
    if not any(v & 32 for v in values):
        label = 'never_in'
    elif not inside:
        label = 'not_continuous_in'
    elif not released:
        label = 'target_touch'
    elif not clear:
        label = 'other_touch_only'
    else:
        label = 'stable'
    first = next((t for t in range(10, len(values)+1) if stable(values[t-10:t])), None)
    return label, first, dict(in_10=inside, target_free_10=released, clear_10=clear,
                              ever_clear=first is not None, lost_clear=first is not None and not clear)


def run():
    groups = [(i, j) for i in range(3, 7) for j in range(3)]
    summary, index = summarize(HERE / 'diagnostic', groups)
    assert summary == read(HERE / 'diagnostic.json')
    totals, rows = {}, []
    for name in MODELS:
        totals[name] = {}
        for stage, cut, steps in [('e0',0,280), ('e2',110,170), ('e3',165,115), ('e2_115',110,115)]:
            counts = Counter(n=0, never_in=0, not_continuous_in=0, target_touch=0, other_touch_only=0, stable=0)
            for case in index:
                if case['model'] != name:
                    continue
                stem = f"{name}-{case['task']}-{case['init']}"
                path = (HERE / 'diagnostic' / f'{stem}-{cut}.json' if cut else
                        PREV / 'diagnostic' / f'{stem}.json')
                r, = (r for r in read(path)['rows'] if r['cell'] == case['cell'])
                values = target_bits(unpack(r, 280)[cut:cut+steps], r['cell'])
                assert len(values) == steps
                label, first, metrics = classify(values)
                assert metrics['clear_10'] == case[stage]
                counts.update(n=1, **{label: 1}, **metrics)
                rows.append(dict(model=name, task=case['task'], init=case['init'], cell=r['cell'],
                                 stage=stage, category=label, first_clear_step=first,
                                 **{k:int(v) for k,v in metrics.items()}))
            assert counts['n'] == 48 and counts['stable'] == counts['clear_10']
            assert counts['in_10'] == counts['target_free_10'] + counts['target_touch']
            assert counts['target_free_10'] == counts['stable'] + counts['other_touch_only']
            assert counts['in_10'] + counts['never_in'] + counts['not_continuous_in'] == 48
            totals[name][stage] = counts
            print(name, stage, dict(counts))
    (HERE / 'endpoint.json').write_bytes((json.dumps(totals, indent=2)+'\n').encode())
    with (HERE / 'endpoint.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    run()
