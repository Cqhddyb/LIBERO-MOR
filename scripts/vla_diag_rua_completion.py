"""RUA completion diagnostics. Call only after validating physical evidence and request identities.

An event is a (verified_terminal_check: bool, agent_declaration: str) pair. An
invalid reply is neither DONE nor a correct negative. Never coerce missing or
unjudged episodes to False. These functions cannot authorise a physical score.
"""
from __future__ import annotations

from collections import Counter


def fraction(k, n):
    if type(k) is not int or type(n) is not int or not 0 <= k <= n:
        raise ValueError('bad opportunity count')
    return dict(n=k, d=n, rate=k/n if n else None)


def _event(value):
    check, answer = value
    if type(check) is not bool or answer not in ('DONE', 'FAILED', 'INVALID'):
        raise ValueError('explicit physical check and parsed declaration required')
    return check, answer


def _correct(item):
    return item[1] == ('DONE' if item[0] else 'FAILED')


def completion(events):
    matrix = Counter(_event(e) for e in events)
    total = sum(matrix.values())
    positive = sum(n for (y,_),n in matrix.items() if y)
    tp, fp = matrix[True,'DONE'], matrix[False,'DONE']
    tn, fn = matrix[False,'FAILED'], matrix[True,'FAILED']
    return dict(opportunities=total, physical=fraction(positive,total), done=fraction(tp+fp,total),
                verified_done=fraction(tp,total), correct_declaration=fraction(tp+tn,total),
                done_if_positive=fraction(tp,positive), failed_if_positive=fraction(fn,positive),
                false_done_among_done=fraction(fp,tp+fp), done_if_negative=fraction(fp,total-positive),
                failed_if_negative=fraction(tn,total-positive),
                invalid_positive=matrix[True,'INVALID'],invalid_negative=matrix[False,'INVALID'])


def contrast(pairs):
    """Keep true label flips separate: a constant reply cannot pass a flip pair."""
    groups = {'flipped':[], 'unchanged':[]}
    for a,b in pairs:
        a,b = _event(a),_event(b)
        groups['flipped' if a[0]!=b[0] else 'unchanged'].append((a,b))
    result = {}
    for name,rows in groups.items():
        valid = [(a,b) for a,b in rows if 'INVALID' not in (a[1],b[1])]
        result[name] = dict(pairs=len(rows), invalid_pairs=len(rows)-len(valid),
                            both_correct=fraction(sum(_correct(a) and _correct(b) for a,b in rows),len(rows)),
                            changed_if_legal=fraction(sum(a[1]!=b[1] for a,b in valid),len(valid)),
                            responses=dict(Counter(a[1]+'->'+b[1] for a,b in rows)))
    return result
