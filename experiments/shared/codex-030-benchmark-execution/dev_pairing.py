"""Dev-only, manifest-only matching preflight. No simulator, policy or training sample reads."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SWAP, DROP = 'P_onmanifold_swap_e1', 'P_onmanifold_drop_recov'
CELLS = ('original_A', 'original_B', 'swapped_A', 'swapped_B')
PINS = {SWAP: '2b6e16270aaec791d0449bd026506747717418a2b5f0eb284ea7b319a3e93d69',
        DROP: '3298f32a4d7b00ce1a696e720421eb18f1bd26bcdda88a01115d5b6a9932741a'}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def project(root):
    out = {}
    for name, pin in PINS.items():
        raw = (root / name / 'manifest.json').read_bytes()
        check(hashlib.sha256(raw).hexdigest() == pin, 'Not a verified allowlisted pool')
        doc = json.loads(raw)
        check(doc['pool'] == name and doc['dev_tasks_only'] == [0, 1, 2] and doc['num_episodes'] == 80
              and doc['action_source'] == 'policy_closed_loop_onmanifold', 'Wrong pool')
        check(all(doc[k] is False for k in ('sealed_holdout_touched', 'diagnostic_tasks_touched',
                                            'sealed_prompt_strings_present')), 'Scope drift')
        out[name] = [[e['task_id'], e['init_index'], e['cell'], e['frames']] for e in doc['episodes']]
    return out


def coverage(rows):
    cells = defaultdict(set)
    for task, init, cell, frames in rows:
        check(type(task) is int and 0 <= task <= 2 and type(init) is int and init >= 0, 'Dev ID')
        check(type(frames) is int and frames > 0 and cell in CELLS, 'Cell or length')
        check(task == 1 or cell.endswith('_A'), 'Not a permitted dev cell')
        cells[cell].add((task, init))
    ids = set().union(*cells.values())
    n = sum(map(len, cells.values()))
    pairs = {k: len(cells['original_' + k] & cells['swapped_' + k]) for k in 'AB'}
    quartets = set.intersection(*(cells[k] for k in CELLS))
    return ids, dict(episodes=len(rows), unique_task_init=len(ids), unique_task_init_cell=n,
                     duplicate_task_init_cell=len(rows)-n, matched_layouts_by_target=pairs,
                     complete_quartets=len(quartets), by_cell={c: len(cells[c]) for c in CELLS})


def summarize(doc):
    check(set(doc) == set(PINS), 'Pool set')
    public = HERE.parent / 'stage8-smolvla-onmanifold-bootstrap/bootstrap_collection_summary.json'
    published = json.loads(public.read_bytes())['pools']
    ids, result = {}, {}
    for name, rows in doc.items():
        pin = published[name]
        check(pin['manifest_sha256'] == PINS[name] and len(rows) == pin['num_episodes'] == 80, name)
        ids[name], all_rows = coverage(rows)
        check(sum(r[3] for r in rows) == pin['total_frames'], 'Frames')
        check(Counter(r[2] for r in rows) == pin['by_cell'], 'Cell counts')
        check(all_rows['unique_task_init_cell'] == pin['total_unique_task_inits'], 'Shard sum')
        by_task = {str(t): coverage([r for r in rows if r[0] == t])[1] for t in range(3)}
        for t, details in by_task.items():
            for cell, n in details['by_cell'].items():
                check(n == pin['shards'].get(f't{t}_{cell}', {}).get('unique_inits', 0), 'Shard')
        result[name] = dict(teacher=pin['teacher_name'], handoff=36 if name == SWAP else 130,
                            all=all_rows, by_task=by_task,
                            every_task_has_quartet=all(x['complete_quartets'] > 0 for x in by_task.values()))
    return dict(schema='dev-pairability-v1', manifest_sha256=PINS, pools=result,
                common_source_inits=len(ids[SWAP] & ids[DROP]), union_source_inits=len(ids[SWAP] | ids[DROP]),
                whole_trajectory_from_home=False, use_for_training=False)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--private-demos', type=Path)
    args = p.parse_args()
    if args.private_demos:
        print(json.dumps(project(args.private_demos), sort_keys=True))
        return
    stored = json.loads((HERE / 'dev_pairing.json').read_bytes())
    result = summarize(stored['rows'])
    check(result == stored['summary'], 'Pairing report drift')
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
