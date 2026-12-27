"""Matched visual decisions: fix the prompt, switch the physical consequence of opening."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path

RECEIVERS = ('plate','basket')
MOVES = ('open','keep')
BUTTONS = ('A','B','INVALID')


def require(test, why):
    if not test:
        raise ValueError(why)


def rate(outcomes):
    flags = list(outcomes)
    require(all(type(x) is bool for x in flags),'unjudged outcome')
    return dict(n=sum(flags),d=len(flags),rate=sum(flags)/len(flags) if flags else None)


def answer(landing,want,first):
    require(landing in RECEIVERS and want in RECEIVERS and first in MOVES, 'unknown receiver or movement')
    return 'A' if (landing==want)==(first=='open') else 'B'


def score(rows):
    """Score complete 2 x 2 x 2 sets. Landing is independently verified, never an agent claim."""
    groups = defaultdict(dict)
    for row in rows:
        require(type(row) is dict and set(row)=={'group','landing','want','first','button'},'unexpected decision')
        key = row['landing'],row['want'],row['first']
        name,button = row['group'],row['button']
        require(type(name) is str and name and button in BUTTONS and key not in groups[name], 'duplicate or malformed decision')
        groups[name][key] = button,button==answer(*key)
    axes = (RECEIVERS,RECEIVERS,MOVES)
    require(groups and all(set(g)==set(product(*axes)) for g in groups.values()),'incomplete visual reversal group')

    def contrast(axis):
        counts = Counter()
        for cells in groups.values():
            for index,(left,a) in cells.items():
                if index[axis]!=axes[axis][0]:
                    continue
                other = list(index)
                other[axis] = axes[axis][1]
                right,b = cells[tuple(other)]
                if 'INVALID' in (left,right):
                    counts['invalid'] += 1
                elif left==right:
                    counts['unchanged'] += 1
                else:
                    require(a==b,'inconsistent reversal')
                    counts['both_correct' if a else 'both_wrong'] += 1
        return {k:counts[k] for k in ('both_correct','both_wrong','unchanged','invalid')}

    singles = [z for group in groups.values() for z in group.values()]
    actions = Counter('INVALID' if b=='INVALID' else first if b=='A' else MOVES[1-MOVES.index(first)]
                      for g in groups.values() for (_,_,first),(b,_) in g.items())
    return dict(single=rate(v for _,v in singles),valid_only=rate(v for b,v in singles if b!='INVALID'),
                actions={m:actions[m] for m in (*MOVES,'INVALID')},buttons={b:sum(b==x for x,_ in singles) for b in BUTTONS},
                same_text_switch_image=contrast(0),same_image_switch_instruction=contrast(1),
                swap_option_order=contrast(2),all_eight=rate(all(v for _,v in g.values()) for g in groups.values()))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('decisions',type=Path)
    print(json.dumps(score(json.loads(p.parse_args().decisions.read_bytes())),indent=2))
