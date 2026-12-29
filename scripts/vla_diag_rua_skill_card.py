"""Freeze stateless, text-only delegations before joining any physical alternatives."""
from __future__ import annotations

import argparse
from collections import Counter
import math
from pathlib import Path

import vla_diag_rua_skill_choice as task
from vla_diag_rua_skill_choice import ROLES, digest, encode, need, read, transfer

SCHEMA = 'rua-two-controller-logits-v1'
BINDINGS = ('A_is_left','A_is_right')


def freeze(manifest, schedule_pin, worker, evidence):
    """Order does not matter for external scores, but every unique input must occur exactly once."""
    need(digest(manifest) == schedule_pin and transfer.valid(worker) and
         set(evidence) == {'schema','schedule','worker','calls'} and evidence['schema'] == SCHEMA and
         evidence['schedule'] == schedule_pin and evidence['worker'] == worker and type(evidence['calls']) is list,
         'wrong schedule, worker or receipt')
    replies, tied = {}, set()
    wait = local = 0
    for record in evidence['calls']:
        need(set(record) == {'question','logits','local_ns','wait_ns'} and
             type(record['logits']) is list and len(record['logits']) == 2, 'wrong score record')
        key = record['question']
        a, b = record['logits']
        need(transfer.valid(key) and key not in replies and
             all(type(x) in (int,float) and math.isfinite(x) for x in (a,b)), 'duplicate or invalid response')
        need(type(record['local_ns']) is type(record['wait_ns']) is int and
             0 < record['local_ns'] <= record['wait_ns'], 'invalid per-call clock')
        wait += record['wait_ns']
        local += record['local_ns']
        if a == b:
            tied.add(key)
        replies[key] = 'A' if a >= b else 'B'
    selected = task.choices(manifest,replies)
    return dict(selected, evidence=digest(evidence), worker=worker, ties=sorted(tied),
                cost=dict(unique=len(replies), wait_ns=wait, local_ns=local))


def stability(keys, votes, physical, ties):
    """Score the two opposite bindings together. The observed skills are fixed within each row."""
    same_input, any_tie, same_and_tie = 0, 0, 0
    groups = {'all':[], 'distinct_without_ties':[]}
    for pair, choice, options in zip(keys, votes, physical, strict=True):
        same = pair[0] == pair[1]
        tie = not ties.isdisjoint(pair)
        same_input += same
        any_tie += tie
        same_and_tie += same and tie
        need(not same or choice[0] != choice[1], 'identical bytes must yield identical symbols')
        left, right = (e['strict'] for e in options)
        good = None if left == right else int(right)
        result = (choice[0] == choice[1], None if good is None else tuple(int(x == good) for x in choice))
        groups['all'].append(result)
        if not same and not tie:
            groups['distinct_without_ties'].append(result)
    def count(rows):
        split = Counter(code for _,code in rows if code is not None)
        n = sum(split.values())
        stable = sum(ok for ok, _ in rows)
        return dict(n=len(rows), stable=stable, changed=len(rows)-stable, one=n,
                    both_right=split[1,1], both_wrong=split[0,0], left_binding_only=split[1,0],
                    right_binding_only=split[0,1], robust_rate=split[1,1]/n if n else None)
    return dict(same_input=same_input, any_tie=any_tie, same_and_tie=same_and_tie,
                **{k:count(v) for k,v in groups.items()})


def changes(physical, old, new):
    cells = Counter()
    switches = 0
    for pair, x, y in zip(physical, old, new, strict=True):
        cells[pair[x]['strict'], pair[y]['strict']] += 1
        switches += x != y
    return dict(switched=switches, gain=cells[False,True], loss=cells[True,False],
                retained=cells[True,True], neither=cells[False,False])


def score(plan, pin, manifest, schedule_pin, worker, evidence, selection, locked, outcomes, receipt):
    """Join once both the physical ledger and the already recorded selections have independent pins."""
    need(digest(selection) == locked and encode(freeze(manifest,schedule_pin,worker,evidence)) == encode(selection),
         'unbound choices')
    table = transfer.check_evidence(plan,pin,outcomes,receipt)
    labels = {k:table[k]['strict'] for route in plan['routes'] for k in transfer.source_keys(route,0)}
    need(digest(task.schedule(plan,pin,labels)[0]) == schedule_pin, 'wrong source supervision')
    queries, options, demo = [], [], []
    for route in plan['routes']:
        training = {k:labels[k] for k in transfer.source_keys(route,0)}
        folds = transfer.decide(route,0,training)
        for g, fold in zip(route['groups'],folds,strict=True):
            for j, q in enumerate(g['prompts']):
                queries.append(q)
                options.append([table[k] for k in g['starts'][1]['keys'][j]])
                demo.append({r:fold['choices'][r][j] for r in ROLES})
    def summarize(rows):
        return transfer.summarize([(q,pair,dict(c,left=0,right=1))
                                  for q,pair,c in zip(queries,options,rows,strict=True)])
    result = dict(plan=pin, schedule=schedule_pin, worker=worker, selection=locked, physical=receipt,
                  cost=selection['cost'], unique_ties=len(selection['ties']), coverage=selection['coverage'],
                  baseline=summarize(demo), paired={}, bindings={})
    choices = selection['choices']
    for role in ROLES:
        keys = [p[role] for p in manifest['positions']]
        result['paired'][role] = stability(keys, [c[role] for c in choices], options, set(selection['ties']))
    for s, name in enumerate(BINDINGS):
        rows = [{r:c[r][s] for r in ROLES} for c in choices]
        card = summarize(rows)
        for role in ROLES:
            item = card['policies'][role]
            item['vs_copy_rule'] = changes(options,[d[role] for d in demo],[c[role] for c in rows])
        card['matched_vs_misbound'] = changes(options,[c['misbound'] for c in rows],[c['matched'] for c in rows])
        result['bindings'][name] = card
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan', type=Path)
    for k in ('pin','worker','schedule'):
        ap.add_argument('--'+k,required=True)
    for k in ('source','answers'):
        ap.add_argument('--'+k,required=True,type=Path)
    ap.add_argument('--selection',type=Path)
    ap.add_argument('--locked')
    ap.add_argument('--physical',type=Path)
    ap.add_argument('--receipt')
    args = ap.parse_args()
    p = read(args.plan)
    m = task.schedule(p,args.pin,read(args.source))[0]
    inputs = (m,args.schedule,args.worker,read(args.answers))
    optional = (args.selection,args.locked,args.physical,args.receipt)
    if not any(optional):
        result = freeze(*inputs)
    else:
        need(all(optional), 'require pinned selection and complete physical alternatives')
        result = score(p,args.pin,*inputs,read(args.selection),args.locked,read(args.physical),args.receipt)
    print(encode(result).decode('ascii'))


if __name__ == '__main__':
    main()
