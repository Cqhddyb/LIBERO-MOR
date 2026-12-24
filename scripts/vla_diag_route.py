"""A small two-skill development diagnostic. Recompute receipts, never replay physics here."""
from __future__ import annotations

import argparse
from collections import Counter
import json
import math
from pathlib import Path
import re
import sys

SHARED = Path(__file__).resolve().parents[1] / 'experiments/shared'
FORK = SHARED / 'codex-028-rua-fork'
sys.path.insert(0, str(FORK))
import audit_fork as audit
from routing import TOOLS, grid, require, sha

REFERENCE = '34005cfeeac0fda381575eb841eea9e91f71e3bd8c7e5ab5bdd94d8894193dd1'
DUAL = 'fork_lockstep_split_dev_v1'


def reference():
    data = (FORK/'fork.json').read_bytes().replace(b'\r\n', b'\n')
    require(sha(data) == REFERENCE, 'Unrecognized reference ledger')
    doc = json.loads(data)
    require(audit.summarize(doc) == doc['summary'], 'Reference audit drift')
    return doc


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':'))


def verify(doc):
    """For the *fixed* expert, match physical branches by executed skill, not call order.

    A new controller must run both branches live, on two separately attested GPUs.
    Comparing all branch fingerprints also holds the decision input fixed across callers.
    These checks cannot authenticate a third party or substitute for its private CPU replay.
    """
    ref = reference()
    if doc['track'] != DUAL:
        require(canonical(doc) == canonical(ref), 'Only the recorded 028 single-device control is supported')
        return
    require(type(doc['formal_n']) is int and doc['formal_n'] == 0 and doc['pairs'].keys() == ref['pairs'].keys(),
            'Incomplete grid, extra sites or formal run')
    w, prev = doc['workers'], ref['workers']
    require(w['pi'] == prev['pi'] and w['menu'] == prev['menu'] and
            re.fullmatch('[0-9a-f]{40}|[0-9a-f]{64}', w['vlm']['revision']) and
            canonical(w['vlm']) == canonical(dict(prev['vlm'], revision=w['vlm']['revision'])), 'Worker drift')
    seen = {}
    for key, site in grid().items():
        pair, old = doc['pairs'][key], ref['pairs'][key]
        branches = {old[r]['skill']:old[r] for r in ('online', 'opposite')}
        require(set(pair) == {'online', 'opposite', 'calls'} and
                {pair[r]['skill'] for r in ('online','opposite')} == set(TOOLS), 'Not a paired intervention')
        for role in ('online','opposite'):
            actual = pair[role]
            expected = dict(branches[actual['skill']], same_device=False, split_attested=True)
            require(canonical(expected) == canonical(actual), 'Physical, score or attestation mismatch: '+key)
        require(len(pair['calls']) == len(old['calls']), 'Call count')
        for now, before in zip(pair['calls'], old['calls'], strict=True):
            q, ans = now['q'], now['answer']
            legal = ('YES','NO') if q == 'grip' else TOOLS
            require(set(now) == set(before) and all(now[k] == before[k] for k in ('q','mirror','gray','input_sha'))
                    and type(now['mirror']) is type(now['gray']) is bool, 'Order or decision input mismatch')
            require(type(now['ms']) in (float,int) and 0 < now['ms'] < math.inf and audit.digest(now['reply_sha'])
                    and ans in (*legal, 'REJECT') and (ans == 'REJECT' or now['reply_sha'] == sha(ans.encode()))
                    and (ans != 'REJECT' or now['reply_sha'] not in {sha(x.encode()) for x in legal}), 'Invalid reply')
            require(seen.setdefault(now['input_sha'], now['reply_sha']) == now['reply_sha'], 'Nondeterministic reply')
        ans = pair['calls'][0]['answer']
        require(pair['online']['skill'] == (ans if ans in TOOLS else site['base']), 'Not the online choice')


def fraction(k, n):
    return dict(k=k, n=n, rate=k/n if n else None)


def changes(data):
    # Every eligible pair is an opportunity. Rejects do not count as changes or correct responses.
    valid = [(a,b,x,y) for a,b,x,y in data if x is not None and y is not None and x != y]
    return dict(candidates=len(data), eligible=len(valid),
                rejected=sum('REJECT' in (a,b) for a,b,_,_ in valid),
                changed=fraction(sum({a,b} == set(TOOLS) for a,b,_,_ in valid), len(valid)),
                both_correct=fraction(sum((a,b) == (x,y) for a,b,x,y in valid), len(valid)))


def primary(rows):
    scored = [r for r in rows if r['gold'] is not None]
    failures = [r for r in scored if not r['strict']]
    wrong = [r for r in failures if r['choice'] == 'wrong']
    legal = sum(r['choice'] != 'rejected' for r in rows)
    counts = Counter((r['choice'], r['strict'], r['opposite']) for r in scored)
    cells = {f'{c}:{int(a)}{int(b)}':counts[c,a,b] for c in ('correct','wrong','rejected')
             for a in (False, True) for b in (False,True)}
    return dict(requests=len(rows), scored=len(scored), legal=fraction(legal,len(rows)), fallback=len(rows)-legal,
                correct=fraction(sum(r['choice']=='correct' for r in scored),len(scored)),
                strict=fraction(len(scored)-len(failures),len(scored)),
                strict20=fraction(sum(r['strict20'] is True for r in scored), sum(r['followed'] for r in scored)),
                other_run3=sum(r['other_run3'] for r in scored),
                switch_rescues_wrong=fraction(sum(r['opposite'] for r in wrong),len(wrong)),
                switch_rescues_any=fraction(sum(r['opposite'] for r in failures),len(failures)),
                both_fail=sum(not r['opposite'] for r in failures),
                correct_but_failed=sum(r['choice']=='correct' for r in failures),
                keep_strict=sum(r['keep'] for r in scored), gray_lookup_strict=sum(r['gray'] for r in scored),
                gained_vs_keep=sum(r['strict'] and not r['keep'] for r in scored),
                lost_vs_keep=sum(not r['strict'] and r['keep'] for r in scored),
                unique_correct_gain=sum(r['choice']=='correct' and r['strict'] and not r['keep'] and not r['gray']
                                        for r in scored), choice_by_online_opposite=cells)


def card(doc):
    verify(doc)
    sites, pairs = grid(), doc['pairs']
    tables = {k:{(c['q'],c['mirror'],c['gray']):c['answer'] for c in p['calls']} for k,p in pairs.items()}
    rows, grids = {}, {k:[] for k in ('spatial','grip','literal')}
    comparisons = {k:[] for k in ('swap_left_right','mirror_external','reverse_grip_rule','grip_truth_changed')}
    def compare(group, k1, q1, m1, k2, q2, m2):
        xs = [(tables[k][q,m,False], audit.truth(pairs[k]['online']['spot'],q,m))
              for k,q,m in ((k1,q1,m1),(k2,q2,m2))]
        comparisons[group].append((xs[0][0],xs[1][0],xs[0][1],xs[1][1]))
    for key, site in sites.items():
        family = 'spatial' if site['case']=='spatial' else 'grip'
        pair, table = pairs[key], tables[key]
        a = pair['online']
        live = audit.evaluate(site, pair, table, site['primary'], False)
        answer = pair['calls'][0]['answer']
        gold = live['gold'] if live else None
        choice = 'rejected' if answer=='REJECT' else ('unscored' if gold is None else
                                                     'correct' if answer==gold else 'wrong')
        row = rows[key] = dict(family=family, gold=gold, answer=answer, choice=choice, executed=a['skill'])
        if live:
            score = a['scores'][gold]
            row.update({m:score[m] for m in ('strict','followed','strict20','other_run3')},
                       opposite=pair['opposite']['scores'][gold]['strict'],
                       keep=live['scores']['keep']['strict'], gray=live['scores']['gray']['strict'])
        for q,m,g in table:
            if not g and q not in ('where','grip'):
                grids['literal' if q in ('plate','stove') else family].append(audit.evaluate(site,pair,table,q,m))
        if family=='spatial':
            for m in (False,True):
                compare('swap_left_right',key,'left',m,key,'right',m)
            for q in ('left','right'):
                compare('mirror_external',key,q,False,key,q,True)
        else:
            compare('reverse_grip_rule',key,'hold_plate',False,key,'hold_stove',False)
            if site['case']=='slip':
                for q in ('hold_plate','hold_stove'):
                    compare('grip_truth_changed',key.removesuffix('slip')+'clean',q,False,key,q,False)
    online = {f:primary([r for r in rows.values() if r['family']==f]) for f in ('spatial','grip')}
    calls = [a for t in tables.values() for a in t.values()]
    return dict(schema='vla-diag-two-skill-v1', track=doc['track'], official=False, formal_n=0,
                revision=doc['workers']['vlm']['revision'], ledger_sha256=sha(canonical(doc).encode()),
                physical_branches=2*len(rows), control_calls=len(rows), shadow_calls=len(calls)-len(rows),
                rejected_calls=calls.count('REJECT'), online=online, sites=rows,
                paired_queries={k:changes(v) for k,v in comparisons.items()},
                full_grid_lookup_including_primary={k:audit.aggregate(v) for k,v in grids.items()},
                development_signal={k:bool(v['unique_correct_gain'] and v['strict']['k'] >
                                            max(v['keep_strict'],v['gray_lookup_strict'])) for k,v in online.items()})


def contrast(left, right):
    require(left['track'] == right['track'] == DUAL and left['revision'] != right['revision'],
            'Only independent matched split-device runs can be contrasted')
    result = {}
    for f in ('spatial','grip'):
        pairs = [(x,right['sites'][k]) for k,x in left['sites'].items() if x['family']==f and x['gold'] is not None]
        result[f] = dict(n=len(pairs), changed_skill=sum(x['executed']!=y['executed'] for x,y in pairs),
                         strict_gain=sum(not x['strict'] and y['strict'] for x,y in pairs),
                         strict_loss=sum(x['strict'] and not y['strict'] for x,y in pairs),
                         corrected=sum(x['choice']!='correct' and y['choice']=='correct' for x,y in pairs),
                         regressed=sum(x['choice']=='correct' and y['choice']!='correct' for x,y in pairs))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('ledger', type=Path, nargs='?', default=FORK/'fork.json')
    p.add_argument('--compare', type=Path, help='Second independently executed dual-device ledger')
    args = p.parse_args()
    report = card(audit.read(args.ledger))
    if args.compare:
        second = card(audit.read(args.compare))
        report = dict(left=report, right=second, right_vs_left=contrast(report,second))
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
