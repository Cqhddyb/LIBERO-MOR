"""Matched memory-source experiments for a *verified* RUA release panel, independent of policy code."""
from __future__ import annotations

from collections import Counter
from itertools import combinations

if __package__:
    from .vla_diag_rua_completion import completion, fraction
    from .vla_diag_rua_recovery import Recovery, compare, transitions
else:
    from vla_diag_rua_completion import completion, fraction
    from vla_diag_rua_recovery import Recovery, compare, transitions


CONTRASTS = (('none', 'same_shown'), ('none', 'other_shown'), ('same_shown', 'other_shown'),
             ('same_masked', 'same_shown'), ('other_masked', 'other_shown'))


def practice_effects(conditions, arms):
    """Each condition is (normal key, interrupted key, eligible on both sides).

    Keys must be the previously registered *parent* keys. Eligibility comes from
    the evaluator's paired routing and physical checks, not from the agent or
    the observed recovery action. Missing receipts are NOT unsuccessful trials.
    """
    conditions = list(conditions)
    keys = [key for a, b, _ in conditions for key in (a, b)]
    if not keys or len(keys) != len(set(keys)) or any(type(e) is not bool for _, _, e in conditions):
        raise ValueError('missing, reused or unjudged opportunity')
    if set(arms) != {k for pair in CONTRASTS for k in pair}:
        raise ValueError('expected no-note and the two sources with/without outcomes')
    ordered = {}
    for arm, items in arms.items():
        by_key = {}
        for r in items:
            if not isinstance(r, Recovery) or r.key in by_key:
                raise ValueError('invalid or repeated recovery')
            by_key[r.key] = r
        if by_key.keys() != set(keys):
            raise ValueError('missing or unexpected condition')
        ordered[arm] = [by_key[k] for k in keys]
    # Check even pairs that will not be plotted (e.g. masked A vs. shown B).
    for before, after in combinations(ordered.values(), 2):
        compare(before, after)
    summaries, appropriate = {}, {}
    for arm, items in ordered.items():
        normal, fault = items[::2], items[1::2]
        eligible = [(a, b) for a, b, (_, _, ok) in zip(normal, fault, conditions, strict=True) if ok]
        ok = [(a.action, b.action) == ('RETRACT', 'RETRY') for a, b in eligible]
        appropriate[arm] = ok
        summaries[arm] = dict(
            normal_strict=fraction(sum(r.strict for r in normal), len(normal)),
            fault_strict=fraction(sum(r.strict for r in fault), len(fault)),
            eligible=fraction(len(eligible), len(normal)), both_appropriate=fraction(sum(ok), len(ok)),
            normal_retries=fraction(sum(a.action == 'RETRY' for a, _ in eligible), len(eligible)),
            fault_retries=fraction(sum(b.action == 'RETRY' for _, b in eligible), len(eligible)),
            invalid_actions=sum(r.action == 'INVALID' for r in items),
            choices=dict(Counter(a.action+'/'+b.action for a, b in eligible)),
            reporting=completion((r.strict, r.declaration) for r in items))
    effects = {}
    for a, b in CONTRASTS:
        effects[a+'_to_'+b] = dict(
            all=compare(ordered[a], ordered[b]),
            interrupted=compare(ordered[a][1::2], ordered[b][1::2]),
            both_appropriate=transitions(zip(appropriate[a], appropriate[b], strict=True)))
    return dict(arms=summaries, effects=effects)
