"""Score a complete history-intervention submission; no model or simulator required."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from exam126 import locked, need
from panel126 import HIDDEN, source
from vla_diag_rua_history import answer, contrasts


def score(spec,buttons):
    rows = []
    for j,b in zip(spec['jobs'],buttons,strict=True):
        s = spec['states'][j['index']]
        rows.append(dict(group=s['group'],landing=s['landing'],want=j['want'],first=j['first'],
                         track=j['track'],shown=j['shown'],button=b))
    return contrasts(rows)


def controls(spec):
    choices = {k:[] for k in ('first','keep','log_only','verified_upper_bound')}
    for j in spec['jobs']:
        w,first,shown = j['want'],j['first'],j['shown']
        keep = 'A' if first=='keep' else 'B'
        choices['first'].append('A')
        choices['keep'].append(keep)
        choices['log_only'].append(keep if shown==HIDDEN else answer(shown,w,first))
        choices['verified_upper_bound'].append(answer(spec['states'][j['index']]['landing'],w,first))
    return {k:score(spec,v) for k,v in choices.items()}


def submission(spec,rows):
    replies = {}
    for r in rows:
        need(type(r) is dict and set(r)=={'question','answer'} and type(r['question']) is str and
             type(r['answer']) is str and r['question'] not in replies,'unexpected or duplicate response')
        b = r['answer'].strip()
        replies[r['question']] = b if b in ('A','B') else 'INVALID'
    need(set(replies)=={j['request'] for j in spec['jobs']},'incomplete or foreign submission')
    return score(spec,[replies[j['request']] for j in spec['jobs']])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--answers',type=Path)
    a = p.parse_args()
    spec = locked()
    result = submission(spec,source.rebuilt.read_submission(a.answers)) if a.answers else controls(spec)
    print(json.dumps(result,indent=2))
