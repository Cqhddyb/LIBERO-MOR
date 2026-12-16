"""Check complete model pairs and summarize the released event logs (standard library)."""
from collections import Counter
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-002'))
from scoring import CELLS, score_quartet


def count(rows):
    return dict(n=len(rows), first_correct=sum(r['first_grasp'] == r['cell'][-1] for r in rows),
                no_grasp=sum(r['first_grasp'] == 'none' for r in rows),
                other_first=sum(r['first_grasp'] == 'other' for r in rows),
                requested_ever=sum(r['t_new'] is not None for r in rows),
                alternative_ever=sum(r['t_old'] is not None for r in rows),
                requested_final=sum(r['window_final'] in ('new_only', 'both') for r in rows),
                stable=sum(r['stable'] for r in rows),
                native_ever=sum(r['source_done'] is not None for r in rows))


def aggregate(directory, tasks, seeds):
    with (HERE.parent / 'codex-004/physical_v1.csv').open(encoding='utf-8') as f:
        table = {(r['source_task'], int(r['init_index']), r['cell']): r for r in csv.DictReader(f)}
    names = sorted({k[0] for k in table})
    comparison, out = {}, {}
    for model in ['intact', 'smol']:
        rows, groups, pairs = [], [], []
        for i in tasks:
            for idx in seeds:
                task = names[i]
                path = directory / f'{model}-{i}-{idx}.json'
                record = json.loads(path.read_text(encoding='utf-8'))
                cells = {r['cell']: r for r in record['rows']}
                assert len(record['rows']) == 4 and set(cells) == set(CELLS)
                for c in CELLS:
                    r = cells[c]
                    k = task, idx, c
                    guide = table[k]
                    assert guide['physics'] == 'witnessed' and r['target'] == guide['target']
                    assert (r['source_task'], r['init_index'], r['model']) == (task, idx, model)
                    assert r['seed'] == 60100 + 100*i + idx and r['max_abs'] <= 1e-6
                    assert r['match_004'] == (r['handover_hash'] == guide['handover_hash'])
                    assert r['complete'] and r['observed_steps'] == r['horizon'] == 280
                    assert r['stable'] == (r['tail'] >= 10)
                    if r['stable']:
                        assert r['window_final'] in ('new_only', 'both') and r['t_new']
                    assert (r['grasp_t'] is None) == (r['first_grasp'] == 'none')
                    for event in ('grasp_t', 't_new', 't_old', 'source_done'):
                        assert r[event] is None or 1 <= r[event] <= 280
                    if model == 'intact':
                        assert r['task_key'] in ('', 'libero_object/' + task)
                    else:
                        assert 0 < r['prompt_tokens'] <= 48 and r['block'] == 10
                    # Within a layout, language and task labels never enter this physical fingerprint.
                    inputs = r['seed'], r['handover_hash'], r['input_hashes']
                    assert inputs == comparison.setdefault((task, idx, c[:-1]), inputs)
                    rows.append(r)
                for layout in ('original', 'swapped'):
                    a, b = cells[layout + '_A'], cells[layout + '_B']
                    assert a['task_key'] == b['task_key']
                    for field, delta in [('chunk_hash', 'chunk'), ('actions_hash', 'all')]:
                        assert (a[field] == b[field]) == (b['delta'][delta] == 0)
                    pairs.append(dict(source=guide['A'], init=idx, layout=layout,
                                      first_changed=a['first_grasp'] != b['first_grasp'],
                                      both_first_correct=(a['first_grasp'], b['first_grasp']) == ('A', 'B'),
                                      **b['delta']))
                scored = score_quartet({c: r['first_grasp'] for c, r in cells.items()})
                groups.append(dict(source=guide['A'], init=idx, choices=scored['choices'],
                                   pattern=scored['pattern'], stable=[cells[c]['stable'] for c in CELLS]))
        out[model] = dict(total=count(rows), exact_handover=sum(r['match_004'] for r in rows),
                          by_cell={c: count([r for r in rows if r['cell'] == c]) for c in CELLS},
                          by_request={tag: count([r for r in rows if r['cell'][-1] == tag]) for tag in 'AB'},
                          matched_layouts=len(pairs), chunk_changed=sum(p['chunk'] > 0 for p in pairs),
                          trajectory_changed=sum(p['all'] > 0 for p in pairs),
                          first_changed=sum(p['first_changed'] for p in pairs),
                          both_first_correct=sum(p['both_first_correct'] for p in pairs),
                          patterns=dict(Counter(g['pattern'] for g in groups)), groups=groups, pairs=pairs)
        print(model, out[model]['total'], out[model]['by_request'], groups)
    return out


if __name__ == '__main__':
    root = HERE / 'pilot'
    report = aggregate(root, [0], [0])
    (root / 'summary.json').write_bytes((json.dumps(report, indent=2) + '\n').encode())
