"""Paired, first-choice-only interventions for a stateless planner.

Only share a continuation if the downstream policy sees the chosen action but
not the original image, previous hidden state, or the intervention name. This
is not a timing protocol. Authenticate the observations and choices upstream.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Path:
    parent: str  # Identity of original task, start, update, fault and downstream controller.
    choice: str  # Full executed action, or canonical digest of all its arguments.


def plan(modes, cases):
    """First mode is factual. Return a complete path map and the ordered missing paths."""
    modes = tuple(modes)
    if not modes or len(set(modes))!=len(modes):
        raise ValueError('need distinct intervention modes')
    panel,missing = {},{}
    for parent,answers in cases:
        if not parent or parent in panel or set(answers)!=set(modes):
            raise ValueError('missing, duplicate or unexpected condition')
        paths = {}
        for mode in modes:
            value = answers[mode]
            if not isinstance(value,str) or not value:
                raise ValueError('use explicit invalid action, not missing evidence')
            paths[mode] = Path(parent,value)
            if paths[mode]!=paths[modes[0]]:
                missing.setdefault(paths[mode],[]).append(mode)
        panel[parent] = paths
    return panel,missing


def transitions(pairs):
    """Count directed changes over matched parents. Do not impute a missing verdict."""
    counts = Counter()
    for x,y in pairs:
        if type(x) is not bool or type(y) is not bool:
            raise ValueError('two observed boolean verdicts required')
        counts['preserved' if x and y else 'lost' if x else 'gained' if y else 'both_failed'] += 1
    return {name:counts[name] for name in ('both_failed','gained','lost','preserved')}
