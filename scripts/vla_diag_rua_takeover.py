"""Restricted live override for the Atlas hybrid host. Never infer physical success here."""
from __future__ import annotations

import json
import math

FORMATS = ('alias', 'literal')
OPEN = (0, 0, 0, 0, 0, 0, -1)
DURATION = 20


def decode(answer, interface):
    """Return the semantic action and an admitted direct vector, never a repaired guess."""
    if interface not in FORMATS or type(answer) is not str:
        raise ValueError('unknown release interface')
    text = answer.strip()
    if text == 'RETRACT':
        return 'RETRACT', None
    if interface == 'alias':
        return ('RETRY', list(OPEN)) if text == 'RETRY' else ('INVALID', None)
    if len(text) <= 128:
        try:
            vector = json.loads(text)
        except ValueError:
            vector = None
        if (type(vector) is list and len(vector) == len(OPEN) and
                all(type(x) in (int, float) and x == y and (x != 0 or math.copysign(1, x) == 1)
                    for x, y in zip(vector, OPEN))):
            return 'RETRY', vector
    return 'INVALID', None


def placement_log(grant):
    """Allow-list a completed *control interval*, with no privileged task feedback."""
    expected = dict(start=140, limit=240, end=240, reason='completed', remaining=40,
                    returned=True, can_act=True)
    if grant != expected or any(type(grant[k]) is not type(v) for k,v in expected.items()):
        raise ValueError('unsettled placement; no receipt available')
    return dict(ticks=[141, 240], executed_ticks=grant['end']-grant['start'],
                control_owner_at_return='direct', outcome='unverified')


def takeover(host, vector):
    """The caller owns the host and must dispatch the remaining retreat separately."""
    if (host.tick != 240 or host.owner != 'direct' or host.remaining != 40 or not host.events or
            decode(json.dumps(vector, allow_nan=False), 'literal')[0] != 'RETRY'):
        raise ValueError('wrong authority, time or override')
    placement_log(host.events[-1])
    receipt = host.submit([vector.copy() for _ in range(DURATION)], frame=240)
    if (receipt != dict(start=240, end=260, remaining=20, writer='direct') or
            host.tick != 260 or host.owner != 'direct'):
        raise ValueError('unverified override; stop the episode')
    return receipt
