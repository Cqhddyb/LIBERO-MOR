"""Paired release diagnostics for independently verified outcomes, not an agent API.

Call only after validating commands, matching prefixes and opportunity eligibility.
The unit is a normal/interrupted pair. No best-arm choice is a new policy result.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

if __package__:
    from .vla_diag_rua_completion import fraction
    from .vla_diag_rua_recovery import transitions
else:
    from vla_diag_rua_completion import fraction
    from vla_diag_rua_recovery import transitions


@dataclass(frozen=True)
class Result:
    strict: bool
    tolerant: bool
    other_run3: bool

    def __post_init__(self):
        if not all(type(x) is bool for x in (self.strict,self.tolerant,self.other_run3)):
            raise ValueError('unjudged branch')


@dataclass(frozen=True)
class Choice:
    direct: Result
    delegate: Result
    selected: str
    observed: Result

    def __post_init__(self):
        if not all(isinstance(x, Result) for x in (self.direct,self.delegate,self.observed)):
            raise ValueError('both branches and the measured policy result required')
        if self.selected not in ('direct','delegate','invalid'):
            raise ValueError('unknown choice')
        if self.selected!='invalid' and self.observed!=getattr(self,self.selected):
            raise ValueError('selected branch disagrees with factual outcome')


@dataclass(frozen=True)
class Pair:
    key: str
    eligible: bool
    normal: Choice
    interrupted: Choice

    def __post_init__(self):
        if (type(self.key) is not str or not self.key or type(self.eligible) is not bool or
                not all(isinstance(x,Choice) for x in (self.normal,self.interrupted))):
            raise ValueError('incomplete pair or missing opportunity status')


def _effects(cases):
    n = len(cases)
    counts = Counter(('neither','delegate_only','direct_only','both')[2*c.direct.strict+c.delegate.strict]
                     for c in cases)
    table = {}
    for arm in ('direct','delegate','observed'):
        table[arm] = {metric:fraction(sum(getattr(getattr(c,arm),metric) for c in cases),n)
                      for metric in ('strict','tolerant','other_run3')}
    failures = [c for c in cases if not c.observed.strict]
    replaceable = sum(c.selected!='invalid' and (c.direct.strict or c.delegate.strict) for c in failures)
    return dict(total=n,results=table,invalid_choices=sum(c.selected=='invalid' for c in cases),
                outcome_types={k:counts[k] for k in ('both','neither','direct_only','delegate_only')},
                switch_rescues_per_failure=fraction(replaceable,len(failures)),
                invalid_failures_with_successful_option=sum(c.selected=='invalid' and
                        (c.direct.strict or c.delegate.strict) for c in failures),
                delegate_to_direct=transitions((c.delegate.strict,c.direct.strict) for c in cases))


def score(pairs):
    rows = list(pairs)
    if not all(isinstance(p,Pair) for p in rows) or len({p.key for p in rows})!=len(rows):
        raise ValueError('missing or duplicate pair')
    eligible = [p for p in rows if p.eligible]
    correct = sum((p.normal.selected,p.interrupted.selected)==('delegate','direct') for p in eligible)
    result = dict(eligible=fraction(len(eligible),len(rows)), appropriate_both=fraction(correct,len(eligible)),
                  always_direct_appropriate_both=fraction(0,len(eligible)),
                  always_delegate_appropriate_both=fraction(0,len(eligible)))
    for label,group in [('scheduled',rows),('opportunities',eligible)]:
        normal = [p.normal for p in group]
        interrupted = [p.interrupted for p in group]
        result[label] = dict(all=_effects(normal+interrupted),normal=_effects(normal),interrupted=_effects(interrupted))
    return result
