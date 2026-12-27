"""Evaluator-only check after reset. No motion, retries, model verdicts or geometry repair."""
from __future__ import annotations

import math


def _finite(x):
    if type(x) not in (int,float) or not math.isfinite(x):
        raise ValueError('finite measurement required')
    return x


def screen(q, limits, cabinet, background, prior):
    """Top/middle/bottom drawers in metres and knob in radians, in that order.

    `cabinet` contains all measured [part, part, signed distance in metres]
    between the cabinet (-1) and moving parts (0,1,2) or between drawers.
    `background` contains robot to unassigned world contact distances, not
    the object's ordinary support. Keep previous failure reasons explicit.
    """
    if len(q) != 4 or len(limits) != 4 or not isinstance(prior,list) or not all(
            isinstance(k,str) and k for k in prior):
        raise ValueError('four joints and explicit legacy screen required')
    margins = []
    for v,(lo,hi) in zip(q,limits,strict=True):
        if not _finite(lo) < _finite(hi):
            raise ValueError('empty joint range')
        margins.append([_finite(v)-lo,hi-v])
    internal = set()
    for a,b,dist in cabinet:
        if a == b or any(type(i) is not int or i not in (-1,0,1,2) for i in (a,b)):
            raise ValueError('unrecognised cabinet contact')
        if _finite(dist) < 0:
            internal.update(i for i in (a,b) if i != -1)
    outside = [i for i,pair in enumerate(margins) if min(pair)<0]
    negative = sum(_finite(v)<0 for v in background)
    reasons = list(prior)
    if internal:
        reasons.append('internal_overlap')
    if outside:
        reasons.append('outside_limits')
    if negative:
        reasons.append('robot_background_overlap')
    return dict(legacy_ok=not prior, margins=margins, outside=outside, overlap=sorted(internal),
                negative_background=negative, reasons=reasons, eligible=not reasons)
