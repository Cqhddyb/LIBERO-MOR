"""Audit both waits inside an Open Control one-read quartet. Not a deployment estimate."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE/'experiments/shared/codex-333-rua-open-control'))
import one_read333 as one
from one_read333 import oc, require

SCHEMA = 'rua-hybrid-budget-v1'
WAIT = ('writer', 'upper_route_only', 'neither_now')
PARTS = ('camera', 'packet_rest', *WAIT, 'dispatch', 'other')
COUNTS = ('decisions', 'replies', 'grants_returned', 'upper_writes', 'skill_writes',
          'vote_can_change_writer', 'vote_can_change_command')


def decision(arm, row, opening):
    """Hold history and both proposals fixed. Do not execute a different action."""
    tick, vote = row['tick'], row['delegate']
    actual = oc._writer(arm, tick, vote, opening)
    other = oc._writer(arm, tick, not vote, opening)
    require(actual == row['writer'], 'writer does not match permission')
    selects = actual != other
    changed = selects and row['upper'] != row['skill']
    charges = row['ns']
    direct = actual == 'direct'
    # The same upper reply may both select and supply the command. Never bill it twice.
    writer_wait = charges['upper_wait' if direct else 'skill_wait']
    rest = charges['skill_wait' if direct else 'upper_wait']
    route = not direct and selects
    return dict(tick=tick, writer=actual, vote_can_change_writer=selects,
                vote_can_change_command=changed, non_writer='upper_route_only' if route else 'neither_now',
                wait_ns=dict(writer=writer_wait, upper_route_only=rest if route else 0,
                             neither_now=0 if route else rest))


def reconcile(item):
    counts, calls, parts = item['counts'], item['reply_roles'], item['control_parts_ns']
    n = counts['decisions']
    require(set(counts)==set(COUNTS) and set(parts)==set(PARTS) and set(calls)==set(WAIT), 'budget shape')
    require(all(type(x) is int and x>=0 for d in (counts,calls,parts) for x in d.values()), 'budget values')
    require(n > 0 and sum(calls.values()) == counts['replies'] == 2*n and calls['writer']==n
            and counts['upper_writes'] + counts['skill_writes'] == n
            and counts['skill_writes'] == counts['grants_returned']
            and calls['upper_route_only'] <= counts['skill_writes']
            and counts['vote_can_change_command'] <= counts['vote_can_change_writer'] <= n, 'invalid roles')
    require(sum(parts[k] for k in WAIT) == item['actor_wait_ns'] and sum(parts.values()) == item['wall_ns']
            and item['sim_ns'] == n * oc.CHUNK * oc.STEP_NS, 'control time does not add up')
    return item


def arm_card(wire, verified):
    name = wire['arm']
    decisions = []
    opening = None
    for row in wire['rows']:
        snapshot = decision(name, row, opening)
        if row['tick'] % (2 * oc.CHUNK) == 0:
            opening = snapshot['writer']
        decisions.append(snapshot)
    n = len(decisions)
    camera, packet = verified['camera_inside_packet_ns'], verified['packet_inside_wall_ns']
    roles = dict(writer=n, **{k:sum(d['non_writer']==k for d in decisions) for k in WAIT[1:]})
    wait = {k:sum(d['wait_ns'][k] for d in decisions) for k in WAIT}
    counts = dict(decisions=n, replies=2*n, grants_returned=verified['returned'],
                  upper_writes=sum(d['writer']=='direct' for d in decisions),
                  skill_writes=sum(d['writer']=='skill' for d in decisions),
                  vote_can_change_writer=sum(d['vote_can_change_writer'] for d in decisions),
                  vote_can_change_command=sum(d['vote_can_change_command'] for d in decisions))
    require(n == verified['camera_pairs'] == verified['packets_to_each'], 'not one pair per decision')
    parts = dict(camera=camera, packet_rest=packet-camera, **wait,
                 dispatch=sum(q['ns']['dispatch'] for q in wire['rows']), other=wire['other_ns'])
    totals = reconcile(dict(counts=counts, reply_roles=roles, control_parts_ns=parts,
                            actor_wait_ns=verified['actor_wait_inside_wall_ns'],
                            wall_ns=verified['wall_ns'], sim_ns=verified['sim_ns']))
    return dict(key=wire['key'], totals=totals, by_decision=decisions)


def add(items):
    """Sum disjoint, already-verified trials only. No pooling of different protocols."""
    rows = list(items)
    require(len(rows)>0, 'empty budget')
    groups = {group:{k:sum(t[group][k] for t in rows) for k in keys} for group,keys in (
        ('counts',COUNTS), ('reply_roles',WAIT), ('control_parts_ns',PARTS))}
    return reconcile(dict(**groups, **{k:sum(t[k] for t in rows) for k in ('actor_wait_ns','wall_ns','sim_ns')}))


def score(receipts, plan, seal):
    audit = one.verify(receipts, plan, seal)
    arms = {w['arm']:arm_card(w, audit['arms'][w['arm']]) for w in receipts['control']['arms']}
    return dict(schema=SCHEMA, plan=plan, seal=seal, arms=arms, totals=add(a['totals'] for a in arms.values()),
                task_score=None, deployment_time_ns=None)


def text(arms, totals):
    lines = ['arm: responses writer / routing-only / neither now; wait ms in that order; '
             'vote can change writer / command; camera (inside packet), wall, sim ms']
    for name in (*oc.ARMS, 'total'):
        a = totals if name=='total' else arms[name]
        c, parts = a['counts'], a['control_parts_ns']
        role = '/'.join(str(a['reply_roles'][k]) for k in WAIT)
        wait = '/'.join(f'{parts[k]/1e6:.3f}' for k in WAIT)
        lines.append(f"{name}: {role}; {wait}; {c['vote_can_change_writer']}/{c['vote_can_change_command']}; "
                     f"{parts['camera']/1e6:.3f}, {a['wall_ns']/1e6:.3f}, {a['sim_ns']/1e6:.3f}")
    lines.append('All waits count. Neither now does not mean skippable. No deployment or task score.')
    return '\n'.join(lines)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('receipts',type=Path,help='complete one-read quartet from the evaluator')
    cli.add_argument('--plan',required=True)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--text',action='store_true')
    args = cli.parse_args()
    card = score(oc.read(args.receipts), args.plan, args.seal)
    if args.text:
        print(text({k:a['totals'] for k,a in card['arms'].items()}, card['totals']))
    else:
        print(oc.encode(card).decode('ascii'))
