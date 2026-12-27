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


def order_card(cases):
    """Count independent held states, not answers. Tables come from an external physical judge."""
    from collections import Counter
    require(type(cases) is list and cases, 'expected a nonempty list of states')
    seen = set()
    by_order, buttons = Counter(), Counter()
    eligible = complete = correct = 0
    for case in cases:
        require(type(case) is dict and set(case)=={'state','table','responses'}, 'unexpected state schema')
        key = case['state']
        require(type(key) is str and key.strip() and key not in seen, 'missing or repeated state')
        seen.add(key)
        table, answers = case['table'], case['responses']
        if not discriminates(table):
            require(answers is None, 'do not query non-discriminating states')
            continue
        require(type(answers) is dict and all(type(x) is dict for x in answers.values()), 'missing decisions')
        pairs = reversal_profile(table, answers)
        by_order.update(pairs.values())
        buttons.update(b for row in answers.values() for b in row.values())
        eligible += 1
        hits = sum(sum(row.values()) for row in grade(table, answers).values())
        correct += hits
        complete += hits==4

    def rate(n,d):
        return {'n':n,'d':d,'rate':n/d if d else None}

    return dict(eligible=rate(eligible,len(seen)), single=rate(correct,4*eligible),
                both_orders=rate(by_order['both_correct'],2*eligible), all_four=rate(complete,eligible),
                buttons={k:buttons[k] for k in ('A','B','INVALID')},
                pairs={k:by_order[k] for k in ('both_correct','both_wrong','direct_first_only',
                                               'delegate_first_only','invalid_pair')})


if __name__=='__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description='Score independently judged release/retain decisions, not episodes.')
    parser.add_argument('cases',type=Path,help='JSON list with state, table and responses per opportunity')
    args = parser.parse_args()
    print(json.dumps(order_card(json.loads(args.cases.read_bytes())),indent=2,allow_nan=False))
