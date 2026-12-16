"""Recount observable events without using branch labels to predict the outcome."""
import argparse
import json
from collections import Counter
from pathlib import Path

from verify import HERE, key, read, write


def describe(r):
    if r['first_grasp'] == 'none':
        return 'no_grasp'
    if r['first_grasp'] != r['cell'][-1]:
        return 'other_first'
    if not r['commanded_lifted']:
        return 'no_lift'
    if not r['commanded_carried']:
        return 'lift_without_carry'
    return 'placed' if r['requested_in'] and r['commanded_status'] == 'pass' else 'incomplete'


def main(directory):
    rows = (sum((read(directory / f'{i}.csv') for i in range(3)), []) if directory
            else read(HERE / 'controls.csv'))
    pilot = {key(r): r for r in read(HERE / 'pilot.csv')}
    expected = {'normal': 'placed', 'opposite': 'other_first', 'open': 'no_grasp', 'early': 'lift_without_carry'}
    assert len(rows) == 48 and {(key(r), r['branch']) for r in rows} == {
        (k, branch) for k in pilot for branch in expected}
    result = {}
    for branch, label in expected.items():
        group = [r for r in rows if r['branch'] == branch]
        for r in group:
            assert r['request'] == pilot[key(r)]['target']
            assert (r['commanded'] != r['request']) == (branch == 'opposite')
            assert (r['rerun'] == '1') == (branch in ('early', 'open'))
        peak = [float(r['commanded_peak_mm']) for r in group]
        result[branch] = dict(events=dict(Counter(describe(r) for r in group)),
                              mismatch=[key(r) for r in group if describe(r) != label],
                              requested_ever=sum(bool(r['requested_in']) for r in group),
                              other_ever=sum(bool(r['other_in']) for r in group),
                              source_done=sum(bool(r['source_done']) for r in group),
                              commanded_peak_range_mm=[min(peak), max(peak)])
    if directory:
        write(HERE / 'controls.csv', rows)
    print(result)
    (HERE / 'control_summary.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--merge', type=Path)
    main(parser.parse_args().merge)
