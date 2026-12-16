"""Recompute paired diagnostics and independent process/hardware controls using only JSON and CSV."""
from collections import Counter
import json

from summarize import HERE, CELLS, aggregate, count

MODELS = ('intact', 'smol')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def export(path, obj):
    path.write_bytes((json.dumps(obj, indent=2, allow_nan=False) + '\n').encode())


def load(directory, model, task, idx, hardware):
    rec = read(directory / f'{model}-{task}-{idx}.json')
    ref = read(HERE / 'pilot' / f'{model}-0-0.json')
    assert rec['gpu'].endswith('RTX ' + hardware)
    for k in ('packages', 'weight_sha256'):
        assert rec[k] == ref[k], k
    cells = {r['cell']: r for r in rec['rows']}
    assert set(cells) == set(CELLS) and len(rec['rows']) == 4
    for r in cells.values():
        assert len(r['input_hashes']) == 5
        assert r['block'] == (8 if model == 'intact' else 10)
        if model == 'intact':
            assert r['task_key'] == 'libero_object/' + r['source_task']
    return rec, cells


def controls():
    results = {}
    for kind in ('4090', '5090'):
        root = HERE / ('repeat' + kind)
        aggregate(root, [0], [0])
        report = {}
        for model in MODELS:
            _, base = load(HERE / 'pilot', model, 0, 0, '4090')
            _, rerun = load(root, model, 0, 0, kind)
            changes = {}
            for cell in CELLS:
                a, b = base[cell], rerun[cell]
                assert a.keys() == b.keys()
                changed = [k for k in a if k != 'input_hashes' and a[k] != b[k]]
                for name, x, y in zip(('agentview', 'wrist', 'eef_pos', 'eef_quat', 'gripper'),
                                      a['input_hashes'], b['input_hashes']):
                    if x != y:
                        changed.append(name)
                changes[cell] = changed
            report[model] = changes
        results[kind] = report
    return results


def summarize_batch(folder, indices):
    tasks = range(3, 7)
    root = HERE / folder
    expected = {f'{model}-{i}-{j}.json' for model in MODELS for i in tasks for j in indices}
    assert {p.name for p in root.glob('*.json')} - {'summary.json'} == expected
    result = aggregate(root, tasks, indices)
    for model in MODELS:
        stats = result[model]
        stats['by_source'] = {}
        one_missing = both_present_changed = both_stable = both_present = 0
        for i in tasks:
            rows = []
            for j in indices:
                rec, cells = load(root, model, i, j, '5090')
                assert rec['device_index'] == (i-3)*2 + j%2
                rows.extend(cells.values())
                for layout in ('original', 'swapped'):
                    a, b = (cells[layout + '_' + s] for s in 'AB')
                    x, y = a['first_grasp'], b['first_grasp']
                    one_missing += (x == 'none') != (y == 'none')
                    both_present += 'none' not in (x, y)
                    both_present_changed += 'none' not in (x, y) and x != y
                    both_stable += a['stable'] and b['stable']
            stats['by_source'][rows[0]['source_task']] = count(rows)
        assert stats['first_changed'] == one_missing + both_present_changed
        stats.update(one_missing=one_missing, both_present=both_present,
                     both_present_changed=both_present_changed, both_stable=both_stable)
    export(root / 'summary.json', result)
    return result


def combine(main, extension):
    """Pool only the two disjoint, already verified diagnostic blocks."""
    result = {}
    for model in MODELS:
        rows, pairs, transitions = [], [], Counter()
        for i in range(3, 7):
            for j in range(10):
                directory = HERE / ('diagnostic' if j < 2 else 'extension')
                _, cells = load(directory, model, i, j, '5090')
                before, after = (cells[c]['first_grasp'] for c in ('original_A', 'swapped_A'))
                transitions[f'{before}_to_{after}'] += 1
                rows.extend(cells.values())
                for layout in ('original', 'swapped'):
                    a, b = (cells[layout + '_' + s] for s in 'AB')
                    x, y = a['first_grasp'], b['first_grasp']
                    pairs.append(dict(task=a['source_task'], layout=layout,
                                      chunk_changed=b['delta']['chunk'] > 0,
                                      trajectory_changed=b['delta']['all'] > 0,
                                      both_first_correct=(x, y) == ('A', 'B'),
                                      both_stable=a['stable'] and b['stable'],
                                      both_present='none' not in (x, y),
                                      both_present_changed='none' not in (x, y) and x != y,
                                      one_missing=(x == 'none') != (y == 'none'),
                                      neither_grasped=x == y == 'none'))

        def stratify(subset, subset_pairs):
            brief = {k: sum(p[k] for p in subset_pairs) for k in pairs[0] if k not in ('task', 'layout')}
            assert brief['both_present'] + brief['one_missing'] + brief['neither_grasped'] == len(subset_pairs)
            return dict(total=count(subset), matched_layouts=len(subset_pairs), **brief,
                        by_cell={c: dict(**count([r for r in subset if r['cell'] == c]),
                                         first=dict(Counter(r['first_grasp'] for r in subset if r['cell'] == c)))
                                 for c in CELLS})

        summary = stratify(rows, pairs)
        summary['same_request_A_original_to_swapped'] = dict(transitions)
        for k in ('matched_layouts', 'chunk_changed', 'trajectory_changed', 'both_first_correct',
                  'both_stable', 'both_present', 'both_present_changed', 'one_missing'):
            assert summary[k] == main[model][k] + extension[model][k]
        for k, n in summary['total'].items():
            assert n == main[model]['total'][k] + extension[model]['total'][k]
        summary.update(by_request={tag: count([r for r in rows if r['cell'][-1] == tag]) for tag in 'AB'},
                       max_abs=max(r['max_abs'] for r in rows), exact_handover=sum(r['match_004'] for r in rows),
                       by_source={task: stratify([r for r in rows if r['source_task'] == task],
                                                 [p for p in pairs if p['task'] == task])
                                  for task in sorted({r['source_task'] for r in rows})})
        result[model] = summary
    export(HERE / 'combined.json', result)


if __name__ == '__main__':
    export(HERE / 'controls.json', controls())
    combine(summarize_batch('diagnostic', range(2)), summarize_batch('extension', range(2, 10)))
