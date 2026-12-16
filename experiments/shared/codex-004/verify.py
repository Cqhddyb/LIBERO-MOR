"""Verify a full run against the archived layouts, pairing, pilot, and event criteria."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'codex-003'
sys.path.insert(0, str(HERE.parent / 'codex-002'))
from scoring import score_batch


def read(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def key(r):
    return r['source_task'], int(r['init_index']), r['cell']


def layouts(path):
    rows = read(path)
    grouped = {(r['task'], int(r['index']), r['layout']): r for r in rows}
    assert len(rows) == len(grouped) == 200
    return grouped


def metrics(rows):
    return dict(n=len(rows), correct_first=sum(r['first_grasp'] == r['cell'][-1] for r in rows),
                grasp=sum(bool(r['held']) for r in rows), lift=sum(bool(r['lifted']) for r in rows),
                carry=sum(bool(r['carried']) for r in rows), ever_in=sum(bool(r['first_in']) for r in rows),
                other_in=sum(bool(r['first_other_in']) for r in rows),
                final_in=sum(r['final'] in ('new_only', 'both') for r in rows),
                stable=sum(r['status'] == 'pass' for r in rows),
                done=sum(bool(r['source_done']) for r in rows),
                done_missed_ever=sum(not r['source_done'] and bool(r['first_in']) for r in rows),
                done_false_ever=sum(bool(r['source_done']) and not r['first_in'] for r in rows),
                done_missed_stable=sum(not r['source_done'] and r['status'] == 'pass' for r in rows),
                done_false_stable=sum(bool(r['source_done']) and r['status'] != 'pass' for r in rows))


def main(directory=None):
    rows = (sum((read(directory / f'{i}.csv') for i in range(10)), []) if directory
            else read(HERE / 'rollouts.csv'))
    actual = {key(r): r for r in rows}
    manifest = {key(r): r for r in read(HERE.parent / 'codex-002/pending_quartets.csv')}
    approach = {key(r): r for r in read(BASE / 'approaches.csv')}
    assert len(actual) == len(rows) == 400 and actual.keys() == manifest.keys() == approach.keys()
    linux, original = layouts(HERE / 'handover.csv'), layouts(BASE / 'wait_layouts.csv')
    pilot = read(HERE / 'pilot.csv')
    assert len({key(r) for r in pilot}) == 12 and all(actual[key(r)] == r for r in pilot)
    inputs, groups = [], defaultdict(list)
    slices = defaultdict(lambda: defaultdict(list))
    for k, r in actual.items():
        task, i, cell = k
        group = task, i
        layout = task, i, cell.split('_')[0]
        guide = manifest[k]
        assert r['target'] == guide['target'] == approach[k]['target']
        assert r['handover_hash'] == linux[layout]['handover_hash']
        assert approach[k]['handover_hash'] == original[layout]['handover_hash']
        assert original[layout]['post_status'] == 'pass'
        for name in ('first_t', 'touch', 'held', 'lifted', 'carried', 'first_in', 'first_other_in', 'source_done'):
            assert not r[name] or 1 <= int(r[name]) <= 235
        assert bool(r['held']) == (int(r['max_streak']) >= 3)
        if r['held']:
            assert int(r['held']) >= int(r['touch']) + 2
        if r['lifted']:
            assert int(r['lifted']) >= int(r['held']) and float(r['peak_mm']) >= 50
        if r['carried']:
            assert int(r['carried']) >= int(r['lifted'])
        if int(r['settled_frames']):
            assert r['final'] in ('new_only', 'both') and r['first_in']
        assert (r['status'] == 'pass') == (bool(r['carried']) and int(r['settled_frames']) >= 10)
        inputs.append(dict(guide, policy='oracle', branch='base', repeat=0, first_grasp=r['first_grasp'],
                           source_hash=original[layout]['source_hash'], layout_hash=original[layout]['layout_hash']))
        groups[group].append(r)
        for name, val in [('cell', cell), ('target', r['target']), ('solver', approach[k]['verdict']),
                          ('split', r['split']), ('request', cell[-1])]:
            slices[name][val].append(r)
    scored = score_batch(inputs)
    assert len(scored) == len(groups) == 100
    complete = {k for k, group in groups.items() if all(r['status'] == 'pass' for r in group)}
    stats = dict(total=metrics(rows), status=dict(Counter(r['status'] for r in rows)),
                 matched_pilot=len(pilot), quartets=len(groups), stable_quartets=len(complete),
                 selection_patterns=dict(Counter(r['pattern'] for r in scored.values())),
                 minimum_pass_tail=min((int(r['settled_frames']) for r in rows if r['status'] == 'pass'), default=None),
                 by={name: {v: metrics(group) for v, group in parts.items()} for name, parts in slices.items()})
    if directory:
        write(HERE / 'rollouts.csv', rows)
    index = [dict(guide, split=actual[k]['split'], handover_hash=actual[k]['handover_hash'],
                  physics='witnessed' if k[:2] in complete else 'review_quartet') for k, guide in manifest.items()]
    write(HERE / 'physical_v1.csv', index)
    (HERE / 'summary.json').write_text(json.dumps(stats, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
    print({k: v for k, v in stats.items() if k != 'by'})
    print(stats['by']['request'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--merge', type=Path)
    main(parser.parse_args().merge)
