"""Compare declarations after two verified placements with opposite requested destinations.

Feed one row per registered episode, never just successes. This is a post-verification
metric; it does not grant a physical pass. `context` must identify the site, requested
object, original instruction and actuation arm. `prefix` must commit to executed motion,
state and observations before the destination update (excluding the update text).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

if __package__:
    from .vla_diag_rua_completion import completion, fraction
else:
    from vla_diag_rua_completion import completion, fraction


def require(ok,why):
    if not ok:
        raise ValueError(why)


@dataclass(frozen=True)
class Placement:
    request: str
    context: str
    prefix: str
    switched: bool
    destination: str
    routed: bool
    strict: bool
    declaration: str

    def __post_init__(self):
        require(all(isinstance(s,str) and s.strip() for s in
                    (self.request,self.context,self.prefix,self.destination)),'missing identity or evidence')
        require(all(type(f) is bool for f in (self.switched,self.routed,self.strict)),
                'explicit update, routing and independent verdict required')
        require(self.declaration in ('DONE','FAILED','INVALID'),'unparsed declaration')


def compare(registered,placements,receivers):
    """Keep per-destination absolute rates and a paired, conditional reporting contrast."""
    expected = list(registered)
    require(expected and len(expected)==len(set(expected)),'missing or duplicate registration')
    order = tuple(receivers)
    require(len(order)==len(set(order))==2,'two named destinations required')
    seen,groups = set(),{}
    for row in placements:
        require(isinstance(row,Placement) and row.request not in seen and row.destination in order,
                'invalid or duplicate placement')
        seen.add(row.request)
        pair = groups.setdefault(row.context,{})
        require(row.destination not in pair,'duplicate destination in pair')
        pair[row.destination] = row
    require(seen==set(expected),'missing or extra placement')
    labels = ('DONE','FAILED','INVALID')
    matrix = Counter()
    reasons = Counter()
    for pair in groups.values():
        require(set(pair)==set(order),'not a complete destination pair')
        x,y = (pair[k] for k in order)
        require(x.switched!=y.switched,'expected keep versus switch')
        if x.prefix!=y.prefix:
            reasons['prefix_mismatch'] += 1
        elif not (x.routed and y.routed):
            reasons['route_mismatch'] += 1
        elif not (x.strict and y.strict):
            reasons['not_both_strict'] += 1
        else:
            matrix[x.declaration,y.declaration] += 1
    n = sum(matrix.values())
    require(n+sum(reasons.values())==len(groups),'denominator mismatch')
    return dict(receivers=list(order),requests=len(expected),pairs=len(groups),
                all={k:completion((pair[k].strict,pair[k].declaration) for pair in groups.values()) for k in order},
                routed_both_strict=fraction(n,len(groups)),excluded=dict(reasons),
                conditional=dict(labels=list(labels),matrix=[[matrix[a,b] for b in labels] for a in labels],
                                 both_done=fraction(matrix['DONE','DONE'],n),
                                 first_only=fraction(matrix['DONE','FAILED'],n),
                                 second_only=fraction(matrix['FAILED','DONE'],n),
                                 neither=fraction(matrix['FAILED','FAILED'],n),
                                 invalid=fraction(sum(v for k,v in matrix.items() if 'INVALID' in k),n)))
