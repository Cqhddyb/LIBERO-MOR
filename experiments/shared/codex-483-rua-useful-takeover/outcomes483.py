"""Offline lookup of delivered suffixes. Never treat an unobserved path as a failure."""
from dataclasses import dataclass
from typing import Mapping

from vla_diag_rua_partial_patch import elapsed_ticks, need

GRID = (0, 1, 4, 7, 8)  # 8 is the no-write reference, not another arm.


@dataclass(frozen=True)
class End:
    strict: bool
    tolerant: bool
    nominal20: bool
    forward_um: int
    longest_dwell: int
    commands: str
    states: str


@dataclass(frozen=True)
class Point:
    start: int
    role: int
    lost: int
    ends: Mapping[int, End]

    def __post_init__(self):
        need(type(self.start) is type(self.role) is type(self.lost) is int and
             self.start in (1, 6, 8, 15) and 0 <= self.role < 4 and self.lost in (2, 9), 'wrong point')
        need(set(self.ends) == set(GRID) and all(type(k) is int for k in self.ends) and
             len({e.commands for e in self.ends.values()}) == len(GRID), 'missing or duplicate path')
        for r in self.ends.values():
            need(all(type(v) is bool for v in (r.strict, r.tolerant, r.nominal20)) and
                 (not r.strict or r.tolerant) and type(r.forward_um) is type(r.longest_dwell) is int and
                 0 <= r.longest_dwell <= 280 and (not r.tolerant or r.longest_dwell >= 20), 'inconsistent event')


def validate(points):
    expected = [(i, j, d) for i in (1, 6, 8, 15) for j in range(4) for d in (2, 9)]
    need([(p.start, p.role, p.lost) for p in points] == expected and
         len({r.commands for p in points for r in p.ends.values()}) == 160, 'incomplete support')


def identify(patch, ticks):
    """A late/no request has a known fallback even if its lag was not sampled."""
    need(type(patch) is bool and type(ticks) is int and ticks >= 0, 'invalid decision or wait')
    if not patch or ticks >= 8:
        return 8
    return ticks if ticks in GRID else None


def paired(reference, comparison):
    need(len(reference) == len(comparison) and all(type(x) is bool for x in reference+comparison), 'missing pair')
    bx = sum(a and b for a, b in zip(reference, comparison))
    saved, harmed = sum(comparison)-bx, sum(reference)-bx
    positive = sum(reference)
    n = len(reference)
    return dict(n=n, fallback=positive, hits=sum(comparison), both=bx, rescue=saved, harm=harmed,
                neither=n-bx-saved-harmed, rescue_given_failure=saved/(n-positive) if n > positive else None,
                harm_given_pass=harmed/positive if positive else None)


def summarize(points, choices, ticks):
    """All 32 form the SR denominator. Return only bounds if a selected path is absent."""
    validate(points)
    selected = [identify(c, t) for c, t in zip(choices, ticks, strict=True)]
    need(len(selected) == 32, 'incomplete decisions')
    pending = [i for i, k in enumerate(selected) if k is None]
    resolved = [(p.ends[8], p.ends[k]) for p, k in zip(points, selected) if k is not None]
    lo = sum(b.strict for _, b in resolved)
    coverage = dict(n=32, patches_requested=sum(choices), has_authority=sum(t < 8 for t in ticks),
                    would_write=sum(k != 8 for k in selected), missing_indices=pending,
                    strict_bounds=[lo, lo+len(pending)], strict=None)
    if pending:
        return coverage
    quiet = [a.strict for a, _ in resolved]
    strict = [b.strict for _, b in resolved]
    return dict(coverage, strict=paired(quiet, strict), tolerant=sum(b.tolerant for _, b in resolved),
                nominal20=sum(b.nominal20 for _, b in resolved),
                by_loss=[sum(strict[::2]), sum(strict[1::2])],
                requests_both=sum(a and b for a, b in zip(strict[::2], strict[1::2])),
                changed_commands=sum(a.commands != b.commands for a, b in resolved),
                changed_states=sum(a.states != b.states for a, b in resolved))


def by_lag(points, choices):
    return {str(d): summarize(points, choices, [d]*len(points)) for d in GRID}


def response(points, patch, waits):
    need(all(type(w) is int and 0 < w < 120_000_000_000 for w in waits), 'invalid round trip')
    lags = list(map(elapsed_ticks, waits))
    return dict(hypothetical=by_lag(points, patch), observed_wait=summarize(points, patch, lags),
                min_lag=min(lags), max_lag=max(lags), total_wait_ns=sum(waits))


def measurements(points):
    validate(points)
    def span(values):
        return [min(values), max(values)]
    def layer(lag, lost):
        group = [p for p in points if p.lost == lost]
        selected = [p.ends[lag] for p in group]
        return dict(strict=paired([p.ends[8].strict for p in group], [e.strict for e in selected]),
                    tolerant=sum(e.tolerant for e in selected), nominal20=sum(e.nominal20 for e in selected),
                    forward_um=span([e.forward_um for e in selected]),
                    longest_dwell=span([e.longest_dwell for e in selected]),
                    held20=sum(e.longest_dwell >= 20 for e in selected))
    by_loss = {str(d): {str(lost): layer(d, lost) for lost in (2, 9)} for d in GRID}
    patterns = []
    for p in points:
        hits = [d for d in GRID if p.ends[d].strict]
        patterns.append(dict(start=p.start, role=p.role, lost=p.lost, strict_at=hits,
                             rescued_at=hits if not p.ends[8].strict else [],
                             harmed_at=[d for d in GRID if d not in hits] if p.ends[8].strict else []))
    return dict(by_loss=by_loss, points=patterns)
