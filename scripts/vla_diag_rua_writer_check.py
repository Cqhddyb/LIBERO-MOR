"""Compare a direct/delegated transport pair without a policy or simulator."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from .vla_diag_rua_live_handoff import WALL_NS, blocks, grants, require
else:
    from vla_diag_rua_live_handoff import WALL_NS, blocks, grants, require


def compare_writers(direct,delegated,*,wall_ns=WALL_NS):
    """Compare the two transport receipts for a matched request and boundary.

    The evaluator must independently bind the same start, policy, reset, instruction
    and physical replay. Matching action summaries alone is not a task score.
    """
    def is_digest(s):
        return type(s) is str and len(s)==64 and all(c in '0123456789abcdef' for c in s)
    require(all(direct[k]==delegated[k] for k in ('ticks','cut','chunk')),'not the same schedule')
    for path,w in (('DD',direct),('SD',delegated)):
        schedule = blocks(path,w['cut'],ticks=w['ticks'],chunk=w['chunk'])
        require(set(w)=={'path','cut','ticks','chunk','queries','acknowledged','returned','actionable',
                         'elapsed_ns','commands','until_cut'} and w['path']==path and
                all(type(w[k]) is int for k in ('acknowledged','returned','actionable','elapsed_ns')) and
                w['acknowledged']==w['ticks'] and w['returned']==w['actionable']==len(grants(schedule,w['ticks'])) and
                0<w['elapsed_ns']<wall_ns and is_digest(w['commands']) and is_digest(w['until_cut']) and
                len(w['queries'])==len(schedule),'incomplete transport')
        for q,(start,n,writer) in zip(w['queries'],schedule,strict=True):
            require(set(q)=={'frame','writer','count','packet','output','sent'} and
                    type(q['frame']) is type(q['count']) is int and
                    (q['frame'],q['count'],q['writer'])==(start,n,writer) and
                    all(is_digest(q[k]) for k in ('packet','output','sent')) and
                    (n<w['chunk'] or q['output']==q['sent']),'query schedule or command changed')
    queries = list(zip(direct['queries'],delegated['queries'],strict=True))
    return dict(queries=len(queries),frames_with_differences={
                    key:[a['frame'] for a,b in queries if a[key]!=b[key]] for key in ('packet','output','sent')},
                identical_prefix=direct['until_cut']==delegated['until_cut'],
                identical_commands=direct['commands']==delegated['commands'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('direct',type=Path)
    ap.add_argument('delegated',type=Path)
    a = ap.parse_args()
    print(json.dumps(compare_writers(json.loads(a.direct.read_bytes()),json.loads(a.delegated.read_bytes())),indent=2))
