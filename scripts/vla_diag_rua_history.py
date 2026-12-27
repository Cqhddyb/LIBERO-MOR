"""Bind evaluator-side route records and audit decision sensitivity to log faults.

Historical commands are not success labels. This module cannot move the robot.
Identifiers come from a trusted, independently checked episode log, not a worker.
"""
from __future__ import annotations

from collections import Counter
import re

if __package__:
    from .vla_diag_rua_visual import BUTTONS, MOVES, RECEIVERS, answer, rate, require, score
else:
    from vla_diag_rua_visual import BUTTONS, MOVES, RECEIVERS, answer, rate, require, score

TRACKS = ('current','crossed','hidden')
HIDDEN = 'withheld'


def route(record, *, episode, start, end, query, expected):
    """Allow only a complete, previously checked command for the specified interval."""
    require(type(record) is dict and set(record)=={'episode','start','end','query','target'}, 'unexpected log fields')
    require(all(type(x) is str and re.fullmatch('[0-9a-f]{64}',x) for x in (episode,query)) and
            type(start) is type(end) is int and 0<=start<end and expected in RECEIVERS, 'bad request context')
    require(all(type(record[k]) is type(v) and record[k]==v for k,v in
                dict(episode=episode,start=start,end=end,query=query,target=expected).items()), 'wrong command record')
    return record['target']


def contrasts(rows):
    """Input rows are verified by the evaluator; no dropping invalid or missing sides."""
    panels = {t:{} for t in TRACKS}
    by_value = {v:[] for v in (*RECEIVERS,HIDDEN)}
    for r in rows:
        require(type(r) is dict and set(r)=={'group','landing','want','first','track','shown','button'}, 'bad row')
        group,land,want,first,track,shown,b = (r[k] for k in ('group','landing','want','first','track','shown','button'))
        require(type(group) is str and group and track in TRACKS and land in RECEIVERS and want in RECEIVERS and
                first in MOVES and b in BUTTONS, 'invalid condition')
        other, = [x for x in RECEIVERS if x!=land]
        require(shown==dict(current=land,crossed=other,hidden=HIDDEN)[track], 'wrong paired history')
        key = group,land,want,first
        require(key not in panels[track], 'duplicate trial')
        cell = {k:v for k,v in r.items() if k not in ('track','shown')}
        panels[track][key] = cell
        by_value[shown].append(cell)
    keys = panels['current'].keys()
    require(keys and all(p.keys()==keys for p in panels.values()), 'missing history arm')
    results = {}
    for name,panel in panels.items():
        data = score(panel.values())
        # The signed condition is not itself the words the model can see.
        # Switching the image inside 'current' also changes the displayed log!
        del data['same_text_switch_image']
        results[name] = data
    image = {v:score(cells)['same_text_switch_image'] for v,cells in by_value.items()}
    pairs = Counter()
    for key in keys:
        b,c = (panels[k][key]['button'] for k in TRACKS[:2])
        correct = answer(*key[1:])
        category = ('neither','crossed_only','current_only','both')[2*(b==correct)+(c==correct)]
        pairs['invalid' if 'INVALID' in (b,c) else category] += 1
    return dict(tracks=results, fixed_text_image=image,
                history_pairs={k:pairs[k] for k in ('both','current_only','crossed_only','neither','invalid')},
                both_histories=rate([True]*pairs['both']+[False]*(len(keys)-pairs['both'])),
                total=len(keys)*3)
