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


def score_registered(registered, pairs):
    """Use a separate predeclared pair roster. Compare fixed actions against actual choices.

    'direct' means retry, 'delegate' means retract. Both retain the original
    upstream decisions. An illegal choice has no binary opposite. In the
    contact table a 'gain' means *more events*, not a better outcome.
    """
    keys = list(registered)
    rows = list(pairs)
    if not keys or len(keys)!=len(set(keys)) or not all(isinstance(p,Pair) for p in rows):
        raise ValueError('nonempty unique roster and verified pairs required')
    if {p.key for p in rows}!=set(keys):
        raise ValueError('missing or unregistered release pair')
    card = score(rows)
    for name,group in [('scheduled',rows),('opportunities',[p for p in rows if p.eligible])]:
        side = card[name]
        side['both_strict'] = {a:fraction(sum(getattr(p.normal,a).strict and getattr(p.interrupted,a).strict
                                     for p in group),len(group)) for a in ('observed','direct','delegate')}
        for arm in ('normal','interrupted','all'):
            choices = [getattr(p,k) for p in group for k in ('normal','interrupted') if arm in ('all',k)]
            other = [(c.observed,c.delegate if c.selected=='direct' else c.direct)
                     for c in choices if c.selected!='invalid']
            side[arm]['selected_direct'] = fraction(sum(c.selected=='direct' for c in choices),len(choices))
            side[arm]['observed_to_opposite'] = {
                metric:transitions((getattr(a,metric),getattr(b,metric)) for a,b in other)
                for metric in ('strict','tolerant','other_run3')}
            side[arm]['observed_to_fixed'] = {
                a:transitions((c.observed.strict,getattr(c,a).strict) for c in choices)
                for a in ('direct','delegate')}
    return card


def evaluate(doc):
    """Read the public pair schema after independent prefix and branch verification."""
    if set(doc)!={'registered','pairs'} or not all(type(doc[x]) is list for x in doc):
        raise ValueError('expected a registration list and a pair list')
    def choice(direct,delegate,selected,observed):
        return Choice(Result(**direct),Result(**delegate),selected,Result(**observed))
    def pair(key,eligible,normal,interrupted):
        return Pair(key,eligible,choice(**normal),choice(**interrupted))
    return score_registered(doc['registered'],[pair(**r) for r in doc['pairs']])


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path,help='JSON: ordered registration and independently verified release pairs')
    args = parser.parse_args()
    print(json.dumps(evaluate(json.loads(args.file.read_bytes())),sort_keys=True,indent=2,allow_nan=False))
