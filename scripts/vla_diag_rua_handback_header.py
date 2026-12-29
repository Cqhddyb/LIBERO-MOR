"""Pure paired accounting for verified hand-back trials; no model or simulator imports."""
from collections import Counter
from dataclasses import dataclass

from vla_diag_rua_completion import fraction
from vla_diag_rua_continuations import transitions


@dataclass(frozen=True)
class Return:
    key: str
    blocked: bool
    choice: str
    strict: bool | None

    def __post_init__(self):
        if (not self.key or type(self.blocked) is not bool or self.choice not in ('RETRACT','RETRY','INVALID')
                or (self.strict is None)!=(self.choice=='INVALID') or type(self.strict) not in (bool,type(None))):
            raise ValueError('an invalid action has no physical verdict; all others require one')


@dataclass(frozen=True)
class Pair:
    normal: Return
    interrupted: Return
    eligible: bool

    def __post_init__(self):
        if (self.normal.key==self.interrupted.key or self.normal.blocked or not self.interrupted.blocked
                or type(self.eligible) is not bool):
            raise ValueError('two distinct matched sides required')

    @property
    def appropriate(self):
        return self.normal.choice=='RETRACT' and self.interrupted.choice=='RETRY'

    @property
    def passed(self):
        return self.normal.strict is True and self.interrupted.strict is True

    @property
    def observed(self):
        return None not in (self.normal.strict,self.interrupted.strict)


def rate(values):
    values = list(values)
    if not all(type(v) is bool for v in values):
        raise ValueError('explicit Boolean required')
    return fraction(sum(values),len(values))


def flatten(pairs):
    rows = [r for p in pairs for r in (p.normal,p.interrupted)]
    if not rows or len({r.key for r in rows})!=len(rows):
        raise ValueError('missing or duplicate requests')
    return rows


def summary(pairs):
    rows = flatten(pairs)
    def results(arm):
        return dict(registered=len(arm),invalid=sum(x.choice=='INVALID' for x in arm),
                    retry=rate(x.choice=='RETRY' for x in arm),strict=rate(x.strict is True for x in arm),
                    given_observed=rate(x.strict for x in arm if x.strict is not None))
    return dict(all=results(rows),normal=results(rows[::2]),blocked=results(rows[1::2]),
                eligible=rate(p.eligible for p in pairs),appropriate_both=rate(p.appropriate for p in pairs if p.eligible),
                strict_both=rate(p.passed for p in pairs),complete=rate(p.observed for p in pairs))


def match(columns):
    rows = [flatten(pairs) for pairs in columns]
    if len(rows)<2 or any([r.key for r in part]!=[r.key for r in rows[0]] for part in rows[1:]):
        raise ValueError('compare the same registered requests in order')
    for aligned in zip(*columns,strict=True):
        if len({pair.eligible for pair in aligned})!=1:
            raise ValueError('different recovery opportunities')
    for aligned in zip(*rows,strict=True):
        for action in ('RETRACT','RETRY'):
            if len({r.strict for r in aligned if r.choice==action})>1:
                raise ValueError('identical action but conflicting physical outcomes')
    return rows


def difference(left,right):
    x,y = match([left,right])
    def section(rows):
        common = [(a,b) for a,b in rows if None not in (a.strict,b.strict)]
        return dict(registered=len(rows),both_valid=len(common),
                    changed=rate(a.choice!=b.choice for a,b in common),
                    actions=dict(Counter(a.choice+'->'+b.choice for a,b in rows)),
                    strict=transitions((a.strict,b.strict) for a,b in common))
    rows = list(zip(x,y,strict=True))
    eligible = [(a,b) for a,b in zip(left,right,strict=True) if a.eligible and a.observed and b.observed]
    return dict(all=section(rows),normal=section(rows[::2]),blocked=section(rows[1::2]),
                appropriate_observed=transitions((a.appropriate,b.appropriate) for a,b in eligible))


def shared(columns):
    rows = match(columns)
    same = list(zip(*rows,strict=True))
    groups = list(zip(*columns,strict=True))
    return dict(all_valid=rate(all(r.strict is not None for r in group) for group in same),
                same_legal_action=rate(len({r.choice for r in group})==1 and group[0].choice!='INVALID'
                                       for group in same),
                strict_everywhere=rate(all(r.strict is True for r in group) for group in same),
                strict_both_everywhere=rate(all(p.passed for p in group) for group in groups),
                appropriate_everywhere=rate(all(p.appropriate for p in group) for group in groups if group[0].eligible))
