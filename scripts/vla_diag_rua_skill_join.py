"""Pair verified clean, forced skills with real agent choices. Not a causal fault classifier.

`site` must bind physical start, permitted sensing, skill implementation, estimate,
controller and budget. `prefix` and `motion` commit to BOTH commands and simulated
states. Never infer the outcome of an interrupted motion from a clean control.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

if __package__:
    from .vla_diag_rua_completion import fraction
else:
    from vla_diag_rua_completion import fraction


def _require(ok, why):
    if not ok:
        raise ValueError(why)


def _label(x):
    return isinstance(x,str) and bool(x.strip())


@dataclass(frozen=True)
class Control:
    site: str
    target: str
    destination: str
    prefix: str
    motion: str
    strict: bool

    def __post_init__(self):
        _require(all(map(_label,(self.site,self.target,self.destination,self.prefix,self.motion)))
                 and type(self.strict) is bool,'missing control is not a failed control')


@dataclass(frozen=True)
class Attempt(Control):
    request: str
    pick: str | None
    route: str | None
    fault_arm: bool
    unchanged_suffix: bool

    def __post_init__(self):
        super().__post_init__()
        _require(_label(self.request) and all(x is None or _label(x) for x in (self.pick,self.route)) and
                 type(self.fault_arm) is bool and type(self.unchanged_suffix) is bool,'unjudged attempt')
        _require(not self.unchanged_suffix or (not self.fault_arm and self.pick and self.route),
                 'clean control cannot verify a different action sequence')


def compare(controls, attempts):
    """Call only on an explicitly enumerated, replay-verified panel of executable controls."""
    table, prefixes = {}, {}
    for c in controls:
        _require(type(c) is Control,'expected forced, not autonomous controls')
        key = c.site,c.target,c.destination
        _require(key not in table,'duplicate control')
        table[key] = c
        _require(prefixes.setdefault((c.site,c.target),c.prefix) == c.prefix,'destination leaked into pickup')
    ids = set()
    used = set()
    counts = Counter()
    losses = Counter()
    for a in attempts:
        _require(type(a) is Attempt and a.request not in ids,'invalid or repeated attempt')
        ids.add(a.request)
        requested = a.site,a.target,a.destination
        _require(requested in table,'missing exact-site control')
        used.add(requested)
        reference = table[requested]
        counts['fixed_pass'] += reference.strict
        counts['strict'] += a.strict
        counts['fixed_and_agent'] += a.strict and reference.strict
        if a.pick is not None:
            _require(prefixes.get((a.site,a.pick)) == a.prefix,'selected pickup does not match executed motion')
            counts['matched_pick_prefix'] += 1
        if a.pick is not None and a.route is not None:
            chosen = a.site,a.pick,a.route
            _require(chosen in table,'unverified skill combination')
            if a.unchanged_suffix:
                _require(table[chosen].motion == a.motion,'unchanged sequence drift')
                if chosen == requested:
                    _require(reference.strict == a.strict,'same commands, states and goal but different verdict')
                counts['full_identity'] += 1
        stage = ('invalid_pick' if a.pick is None else 'other_pick' if a.pick != a.target else
                 'invalid_route' if a.route is None else 'other_route' if a.route != a.destination else
                 'both_selected')
        counts[stage] += 1
        if reference.strict and not a.strict:
            losses[stage] += 1
    n = len(ids)
    _require(used == set(table),'unpaired control in declared panel')
    stages = ('invalid_pick','other_pick','invalid_route','other_route','both_selected')
    return dict(trials=n, distinct_references=len(used), matched_pick_prefix=counts['matched_pick_prefix'],
                exact_unchanged_motions=counts['full_identity'], strict=fraction(counts['strict'],n),
                fixed_pass=fraction(counts['fixed_pass'],n),
                strict_given_fixed_pass=fraction(counts['fixed_and_agent'],counts['fixed_pass']),
                first_selection_difference={k:counts[k] for k in stages},
                fixed_pass_agent_fail={k:losses[k] for k in stages})
