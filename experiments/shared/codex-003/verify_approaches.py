"""Reconcile the pre-registered position, angle and contact criteria with solver status."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def main():
    manifest = read(HERE.parent/'codex-002/pending_quartets.csv')
    rows = read(HERE/'approaches.csv')
    waits = read(HERE/'wait_layouts.csv')
    handovers = {(r['task'],r['index'],r['layout']):r['handover_hash'] for r in waits}
    def key(row):
        return row['source_task'], row['init_index'], row['cell'], row['target']
    if len(rows) != 400 or len(set(map(key,rows))) != 400 or set(map(key,rows)) != set(map(key,manifest)):
        raise ValueError('Missing, duplicate or extraneous pose')
    if len(waits) != len(handovers) or len(handovers) != 200:
        raise ValueError('Unexpected number of handover states')
    groups = defaultdict(list)
    flags = Counter()
    for r in rows:
        task, idx, cell, _ = key(r)
        if r['handover_hash'] != handovers[task,idx,cell.split('_')[0]]:
            raise ValueError('Handover state differs from the stability check')
        # Read the measured values separately from the solver's stopping condition.
        ok = float(r['position_mm']) <= 5 and float(r['rotation_deg']) <= 5 and not r['contacts']
        groups[task,idx].append(ok)
        if 'solver' in r['verdict'].split('|'):
            flags[int(r['evaluations'])] += 1
    if len(groups) != 100 or any(len(conditions) != 4 for conditions in groups.values()):
        raise ValueError('Invalid group size')
    result = dict(conditions=len(rows), matched_layouts=len(handovers),
                  criteria_pass=sum(sum(group) for group in groups.values()),
                  complete_groups_pass=sum(all(group) for group in groups.values()),
                  solver_flags_by_evaluations=dict(flags),
                  pass_including_solver_termination=sum(r['verdict']=='pass' for r in rows))
    text = json.dumps(result,indent=2,sort_keys=True)+'\n'
    (HERE/'criteria_summary.json').write_text(text,encoding='utf-8',newline='\n')
    print(text)


if __name__ == '__main__':
    main()
