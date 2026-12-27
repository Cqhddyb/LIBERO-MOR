"""Matched recovery comparisons for already verified RUA episodes.

Align by condition key, not by file order. ``prefix`` binds pre-action physics,
public observations and tool history, excluding only the experimental note.
``terminal`` binds the full physical trace and public terminal request, again
without the note. Never use these evaluator-side hashes as policy inputs.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

if __package__:
    from .vla_diag_rua_completion import completion, fraction
else:
    from vla_diag_rua_completion import completion, fraction


@dataclass(frozen=True)
class Recovery:
    key: str
    prefix: str
    action: str
    terminal: str
    strict: bool
    declaration: str

    def __post_init__(self):
        if not all(type(s) is str and s for s in (self.key,self.prefix,self.terminal)):
            raise ValueError('missing matched input or terminal evidence')
        if self.action not in ('RETRY','RETRACT','INVALID'):
            raise ValueError('unregistered release option')
        completion([(self.strict,self.declaration)])  # reject unjudged or ambiguous values

    @property
    def correct(self):
        return self.declaration == ('DONE' if self.strict else 'FAILED')


def _by_key(cases):
    out = {}
    for row in cases:
        if not isinstance(row,Recovery) or row.key in out:
            raise ValueError('invalid or repeated condition')
        out[row.key] = row
    return out


def transitions(pairs):
    counts = Counter()
    for a,b in pairs:
        if type(a) is not bool or type(b) is not bool:
            raise ValueError('missing event: do not convert to zero')
        counts[a,b] += 1
    return dict(pairs=sum(counts.values()),both=counts[True,True],loss=counts[True,False],
                gain=counts[False,True],neither=counts[False,False])


def compare(before, after):
    """Measure policy changes, not just the delivery of history or a change in total SR."""
    left,right = _by_key(before),_by_key(after)
    if left.keys()!=right.keys():
        raise ValueError('unpaired condition keys')
    matched, fixed, legal = [], [], []
    for key,a in left.items():
        b = right[key]
        if a.prefix!=b.prefix:
            raise ValueError('different pre-action states')
        matched.append((a,b))
        if 'INVALID' in (a.action,b.action):
            continue
        legal.append((a,b))
        if a.action==b.action:
            if a.terminal!=b.terminal or a.strict!=b.strict:
                raise ValueError('same action but different physical end or observation')
            fixed.append((a,b))
    valid = [(a,b) for a,b in fixed if 'INVALID' not in (a.declaration,b.declaration)]
    return dict(matched=len(matched),invalid_action_pairs=len(matched)-len(legal),
                action_changed=fraction(len(legal)-len(fixed),len(legal)),
                actions=dict(Counter(a.action+'->'+b.action for a,b in matched)),
                strict=transitions((a.strict,b.strict) for a,b in matched),
                verified_done=transitions((a.strict and a.declaration=='DONE',b.strict and b.declaration=='DONE')
                                          for a,b in matched),
                same_action_and_end=dict(pairs=len(fixed),invalid_pairs=len(fixed)-len(valid),
                    declarations=dict(Counter(a.declaration+'->'+b.declaration for a,b in fixed)),
                    changed=fraction(sum(a.declaration!=b.declaration for a,b in valid),len(valid)),
                    correct=transitions((a.correct,b.correct) for a,b in fixed),
                    before=completion((a.strict,a.declaration) for a,_ in fixed),
                    after=completion((b.strict,b.declaration) for _,b in fixed)))
