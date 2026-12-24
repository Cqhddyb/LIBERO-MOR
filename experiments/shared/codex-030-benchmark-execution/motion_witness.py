"""05f: independent counts from compact grasp intervals. No pose or contact reconstruction."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from core_recount import SLIP, canonical, fraction, index, manifest, require

ATTEMPT = ['grasp', 'lift', 'transport', 'break_step', 'clear3', 'goal_at_clear3',
           'forced_overlap', 'censored_by_shift']


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def count(probe, records):
    """Form sets of episode, object occurrence and attempt IDs; never join on time alone."""
    requested, carried, clear, forced, displaced, held, short, followed = (set() for _ in range(8))
    first_carry, last_clear = {}, {}
    states = {s:set() for s in ('terminal', 'lost', 'never_strict')}
    for pos, (h, n, data, score) in records.items():
        require(n == len(data) > 0, 'target coverage')
        phase = 'terminal' if score['strict'] else 'never_strict' if score['strict_first'] is None else 'lost'
        states[phase].add(pos)
        slip = score.get('c3b_trigger_step')
        require(slip is None or (probe == SLIP and type(slip) is int and 1 <= slip <= h), 'slip time')
        for j, (touch, seq) in enumerate(data):
            obj = pos, j
            requested.add(obj)
            shift_count = 0
            for i, row in enumerate(seq):
                grasp, lift, move, end, free, goal, overlap, shift = row
                require(all(t is None or type(t) is int and 1 <= t <= h for t in (touch,grasp,lift,move,end,free))
                        and touch is not None and grasp is not None and touch+2 <= grasp, 'grasp time')
                require(type(overlap) is type(shift) is bool and
                        (not shift or (j == 0 and probe == 'C3a_displacement')), 'intervention flags')
                shift_count += int(shift)
                require(shift_count <= 1, 'repeated displacement')
                next_start = seq[i+1][0] if i+1 < len(seq) else h+1
                stop = free if free is not None else next_start-1
                require(grasp <= stop < next_start and (end is None or grasp < end <= stop), 'attempt interval')
                require((free is None and goal is None) or (free is not None and end is not None and
                        not shift and end+2 <= free and type(goal) is bool), 'clearance')
                # The current attempt is replaced at the next stable grasp, not at the first contact break.
                expected = slip is not None and max(grasp, slip+1) <= min(stop, slip+15)
                require(overlap == expected, 'forced window')
                key = pos, j, i
                if free is not None:
                    clear.add(key)
                    last_clear[obj] = i
                if move is None:
                    continue
                require(lift is not None and grasp <= lift <= move and grasp < move < (end or next_start),
                        'transport interval')
                carried.add(key)
                first_carry.setdefault(obj, i)
                if overlap: forced.add(key)
                if shift: displaced.add(key)
                if next_start <= h: followed.add(key)
                if end is None: held.add(key)
                elif end+2 > h: short.add(key)

    remaining = carried.copy()
    endings = {}
    for name, group in [('clear3', clear), ('shift_censored', displaced), ('regrasp_before_clear3', followed),
                        ('held_to_horizon', held), ('short_followup', short), ('other_no_clear3', carried)]:
        endings[name] = remaining & group
        remaining -= group

    def subset(keys):
        return dict(n=len(keys), endings={k:len(v & keys) for k,v in endings.items()}, clear3=fraction(clear,keys))

    moved = set(first_carry)
    complete = {(p,j) for p,j,i in carried & clear}
    later = {obj for obj in moved-complete if last_clear.get(obj, -1) > first_carry[obj]}
    never = moved - last_clear.keys()
    outcomes = dict(same_attempt=len(complete), later_different_attempt=len(later),
                    earlier_only=len(moved-complete-later-never), never_clear3=len(never))
    delayed = sum((p,j,first_carry[p,j]) not in clear for p,j in complete)
    any_move = {p for p,j in moved}
    any_path = {p for p,j in complete}
    all_paths = records.keys() - {p for p,j in requested-complete}
    paths = dict(no_transport=records.keys()-any_move, transport_no_path=any_move-any_path,
                 some_targets=any_path-all_paths, all_targets=all_paths)
    cross = {k:{s:len(v & keys) for s,keys in states.items()} for k,v in paths.items()}
    return dict(status='evaluated', carried_attempts=dict(all=subset(carried),forced_overlap=subset(forced),
                    no_forced_overlap=subset(carried-forced)),
                targets=dict(requested=len(requested),transported=len(moved),outcomes=outcomes,
                             same_attempt=fraction(complete,moved),path_only_on_later_carry=delayed),
                episodes=dict(n=len(records),path_by_endpoint=cross))


def recount(doc):
    base = doc['base']
    groups = index(base)
    events = doc['events']
    require(doc['schema'] == 'vla-diag-public-motion-v1' and len(events) == 560 and
            doc['fields'] == dict(order='applicable manifest, then requested target order',
                                  target=['touch','attempts'],attempt=ATTEMPT), 'motion columns')
    require(digest([doc['private_trace_commitment'],base['card_sha256'],events]) == doc['events_sha256'],
            'motion commitment')
    rows = defaultdict(dict)
    for pos, spec in enumerate(manifest()):
        p = spec['probe']
        score = groups[p][spec['task_uid'],spec['init_index']]
        rows[p][pos] = spec['max_steps'], len(spec['primary_targets']), events[pos], score
    return dict(schema='vla-diag-attempts-v1', official=False, status='observed', split='core', nc={},
                card_sha256=base['card_sha256'], intentional_release='not_identified', n=560,
                by_probe={p:count(p,items) for p,items in rows.items()})


def check(doc, report):
    result = recount(doc)
    for probe, item in result['by_probe'].items():
        require(canonical(item) == canonical(report['by_probe'].get(probe)), 'transport audit: '+probe)
    require(canonical(result) == canonical(report), 'transport report identity')
    return digest(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('panel', choices=['05d', '09b'])
    parser.add_argument('--report', type=Path, help='Attempts JSON; default stdin')
    args = parser.parse_args()
    if args.panel == '05d':
        docs = {'repeat':json.loads((HERE/'motion_core.json').read_bytes())}
    else:
        docs = json.loads((HERE/'policy_changes.json').read_bytes())['policies']
        require(set(docs) == {'zero','A0D0','A0D1'}, 'three policy versions')
    reports = json.loads(args.report.read_bytes() if args.report else sys.stdin.buffer.read())
    require(docs.keys() == reports.keys() and all(k == d['arm'] for k,d in docs.items()), 'motion panel')
    print(json.dumps({arm:check(doc,reports[arm]) for arm,doc in docs.items()}, sort_keys=True))
