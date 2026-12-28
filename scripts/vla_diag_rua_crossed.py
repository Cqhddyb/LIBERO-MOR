"""Score routing mistakes with *the receiving robot's own* two verified continuations.

Standard library only. Reuses the two-action release schema; never accepts a
reported success as a substitute for the independent physical outcomes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from .vla_diag_rua_rescue import evaluate, transitions
else:
    # In isolated mode the script directory is not on the import path.
    if __name__=='__main__':
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parent))
    from vla_diag_rua_rescue import evaluate, transitions


def _transition(records):
    cell = transitions(records)
    return dict(**cell,bound=cell['both']+cell['loss'],crossed=cell['both']+cell['gain'])


def _arm(rows):
    # The incoming word indexes this side's outcomes, never the other side's observations.
    metrics = {k:_transition((case['observed'][k],case[word][k]) for case,word in rows)
               for k in ('strict','tolerant','other_run3')}
    return dict(n=len(rows),changed=sum(case['selected']!=word for case,word in rows),
                direct=_transition((case['selected']=='direct',word=='direct') for case,word in rows),**metrics)


def _group(pairs):
    normal = [(p['normal'],p['interrupted']['selected']) for p in pairs]
    interrupted = [(p['interrupted'],p['normal']['selected']) for p in pairs]
    joined = zip(normal,interrupted,strict=True)
    paired = _transition((a['observed']['strict'] and b['observed']['strict'],a[x]['strict'] and b[y]['strict'])
                         for (a,x),(b,y) in joined)
    all_rows = _arm(normal+interrupted)
    if all_rows['direct']['bound']!=all_rows['direct']['crossed'] or all_rows['changed']%2:
        raise ValueError('not a two-way exchange')
    return dict(pairs=len(pairs),changed_pairs=all_rows['changed']//2,both_strict=paired,
                normal=_arm(normal),interrupted=_arm(interrupted),all=all_rows)


def score(doc):
    """Require ordered paired evidence and two valid choices. Counts, not new policy scores.

    The upstream evaluator must check episode IDs, objective, exact physical
    prefixes and both suffixes before constructing a pair. This projection
    cannot authenticate the source, infer missing alternatives or measure cost.
    """
    evaluate(doc)  # validate both outcomes and equality of the chosen one to the original
    rows = doc['pairs']
    if [p['key'] for p in rows]!=doc['registered']:
        raise ValueError('pair order differs from registration')
    if any(p[side]['selected'] not in ('direct','delegate') for p in rows for side in ('normal','interrupted')):
        raise ValueError('no crossed physical evidence for an invalid choice')
    return dict(schema='rua-crossed-release-v1',scheduled=_group(rows),
                opportunities=_group([p for p in rows if p['eligible']]))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path,help='independently checked paired two-action outcomes')
    print(json.dumps(score(json.loads(parser.parse_args().file.read_bytes())),sort_keys=True,indent=2))
