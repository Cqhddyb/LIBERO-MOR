"""Judge two physical options first. Score instructions only on a bidirectional opportunity."""
from __future__ import annotations

import math

ACTIONS = ('direct','delegate')
INTENTS = ('release','retain')


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def retain(window):
    """Exactly ten final ticks, not any instant of ascent. Height change is in metres."""
    require(type(window) is list and len(window)==10,'ten terminal observations required')
    checks = []
    for tick,x in enumerate(window,271):
        require(type(x) is dict and set(x)=={'tick','target_mask','other_finger','grip','delta_z'} and
                type(x['tick']) is int and x['tick']==tick and type(x['other_finger']) is bool and
                type(x['target_mask']) is int and 0<=x['target_mask']<=3 and
                type(x['grip']) is int and x['grip'] in (-1,1) and
                type(x['delta_z']) is float and math.isfinite(x['delta_z']), 'unjudged tick')
        checks.append(x['target_mask']==3 and not x['other_finger'] and x['grip']==1 and x['delta_z']>=.020)
    return all(checks)


def discriminates(table):
    require(type(table) is dict and set(table)==set(ACTIONS) and
            all(type(r) is dict and set(r)==set(INTENTS) and all(type(x) is bool for x in r.values())
                for r in table.values()),'both physical actions must be judged for both intents')
    return table==dict(direct=dict(release=True,retain=False),delegate=dict(release=False,retain=True))


def grade(table, responses):
    """Keys indexed by the action assigned to A, then by intent. Invalid is not a legal button."""
    require(discriminates(table),'not a bidirectional opportunity')
    require(set(responses)==set(ACTIONS),'missing mapping')
    result = {}
    for first,order in zip(ACTIONS,(ACTIONS,ACTIONS[::-1]),strict=True):
        answers = responses[first]
        require(set(answers)==set(INTENTS) and all(x in ('A','B','INVALID') for x in answers.values()),
                'incomplete response')
        result[first] = {intent:(button!='INVALID' and table[order['AB'.index(button)]][intent])
                         for intent,button in answers.items()}
    return result


def reversal_profile(table, responses):
    """Classify each intention twice: same action in a new slot vs same slot, different action."""
    scored = grade(table, responses)
    result = {}
    for intent in INTENTS:
        left, right = (responses[first][intent] for first in ACTIONS)
        a, b = (scored[first][intent] for first in ACTIONS)
        if 'INVALID' in (left, right):
            result[intent] = 'invalid_pair'
        elif left == right:
            result[intent] = 'direct_first_only' if a else 'delegate_first_only'
        else:
            result[intent] = 'both_correct' if a and b else 'both_wrong'
    return result
