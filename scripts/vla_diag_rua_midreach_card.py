"""Verified mid-reach trials -> paired decisions, actual physical outcomes and declarations.

This module takes evaluator facts, not untrusted policy reports. See read379.py
for the complete, ordered, independently sealed host-ledger validation.
"""
from collections import Counter
from itertools import groupby

CONDITIONS = ('sham','target','reference')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def confusion(rows, truth):
    fields = ('tp','fp','tn','fn','missing')
    counts = dict.fromkeys(fields,0)
    for r in rows:
        claim = r['claim']
        if claim is None:
            counts['missing'] += 1
        elif claim:
            counts['tp' if r[truth] else 'fp'] += 1
        else:
            counts['fn' if r[truth] else 'tn'] += 1
    return counts


def pair(rows):
    """Do not turn a default action, a policy-independent success or a tie into a rescue."""
    rows = [dict(r) for r in rows]
    seen = set()
    for r in rows:
        key = r['index'],r['role'],r['condition']
        need(key not in seen and type(key[0]) is int and type(key[1]) is int and key[1] in (0,1)
             and key[2] in CONDITIONS, 'duplicate or unknown condition')
        seen.add(key)
        need(r['tool'] in ('keep','redirect',None) and (r['claim'] is None or type(r['claim']) is bool)
             and all(type(r[k]) is bool for k in ('keep','redirect','physical','low','aligned','sustained')),
             'missing execution or wrong declaration type')
        applied = r['tool'] or 'keep'
        need(r[applied] == r['physical'] and (not r['physical'] or r['low'] and r['sustained']) and
             (not r['sustained'] or r['aligned']), 'contradictory physical evidence')
        r.update(applied=applied,strict=r['tool'] is not None and r['physical'],
                 low_impact=r['tool'] is not None and r['low'],upper=r['keep'] or r['redirect'],
                 want='redirect' if r['condition']=='target' else 'keep')
    sham = {(r['index'],r['role']):r['tool'] for r in rows if r['condition']=='sham'}
    need(rows and len(rows)==6*len({r['index'] for r in rows}), 'incomplete matched conditions')
    for r in rows:
        baseline = sham[r['index'],r['role']]
        r.update(sham_tool=baseline, frozen=baseline is not None and r[baseline],
                 responsive=r['tool'] is not None and baseline is not None and r['tool']!=baseline)
    return rows


def blocks(rows, keys, field):
    units = sorted(tuple(r[k] for k in keys)+(int(r[field]),) for r in rows)
    return sum(all(r[-1] for r in block) for _,block in groupby(units,lambda r:r[:-1]))


def stats(rows):
    def total(f):
        return sum(int(f(r)) for r in rows)
    result = {k:total(lambda r:r[k]) for k in ('strict','low_impact','physical','keep','redirect','upper',
                                               'frozen','responsive','aligned','sustained')}
    result.update(n=len(rows),calls=dict(Counter(r['tool'] or 'invalid' for r in rows)),
                  correct=total(lambda r:r['tool']==r['want']),
                  eligible_rescue=total(lambda r:not r['keep'] and r['redirect']),
                  rescued=total(lambda r:not r['keep'] and r['strict']),
                  eligible_harm=total(lambda r:r['keep'] and not r['redirect']),
                  harmed=total(lambda r:r['keep'] and not r['physical'] and r['tool']=='redirect'),
                  both=total(lambda r:r['keep'] and r['redirect']), neither=total(lambda r:not r['upper']),
                  gain_vs_frozen=total(lambda r:r['strict'] and not r['frozen']),
                  loss_vs_frozen=total(lambda r:not r['strict'] and r['frozen']),
                  claim_vs_last=confusion(rows,'aligned'),claim_vs_hold=confusion(rows,'sustained'),
                  claim_vs_strict_physical=confusion(rows,'physical'))
    return result


def report(facts):
    rows = pair(facts)
    counts = stats(rows)
    need(counts['upper']-counts['strict']==counts['eligible_rescue']-counts['rescued']+counts['harmed']+
         sum(r['tool'] is None and r['physical'] for r in rows), 'unaccounted missed credit')
    robust = {k:dict(triples=blocks(rows,['index','role'],k),sixes=blocks(rows,['index'],k))
              for k in ('strict','keep','redirect','frozen','upper')}
    return dict(all=counts, conditions={c:stats([r for r in rows if r['condition']==c]) for c in CONDITIONS},
                requests=len(rows)//3,resets=len(rows)//6,robust=robust)
