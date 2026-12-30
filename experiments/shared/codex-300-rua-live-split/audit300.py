"""Read-only, dependency-free cross-check against previously sealed physics. Not a controller."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-293-rua-split-repair')]
import plan300 as p
from plan300 import h,need,pin
import audit293 as old
from seal293 import REST


@lru_cache(None)
def reference():
    rows = old.load(old.HERE/'pilot.json.gz',old.PILOT)+old.load(old.HERE/'rest.json.gz',REST)
    need(pin([r['ticket'] for r in rows])==old.PLAN,'old roster')
    return rows


def audit(rows,phase):
    need(phase in ('control','dev','transfer'),'unknown phase')
    profile = p.CONTROL if phase=='control' else p.PEER
    ids = range(16,600) if phase=='transfer' else range(16)
    tickets,bank = p.public(),reference()
    packets = set()
    for i,row in zip(ids,rows,strict=True):
        q = tickets[i]
        p.verify(q,profile,row)
        receipt = row['receipt']
        for d in receipt['decisions']:
            packets.add(d['question'])
        if receipt['arm'] is None:
            continue
        branch = bank[4*(i//2)+h.base.ARMS.index(receipt['arm'])]
        t,d = branch['ticket'],branch['physical']
        need(t['slot']==q['slot'] and t['branch']==q['initial'] and t['arm']==receipt['arm'] and
             row['physical']==branch['replay']==pin(d) and
             [x['end']['state'] for x in receipt['returns']]==d['ends'],'live dynamics did not match control')
        y = h.judge.adjudicate(q['goal'],h.judge.names(t['scene']),t['arm'],d['streams'],d['events'],d['modes'])
        need(pin(y)==pin(receipt['outcome']),'different verdict under user goal')
    info = dict(rows=len(rows),digest=pin(rows),distinct_questions=len(packets),
                ticks=sum(row['replay']['ticks'] for row in rows),
                grants=sum(len(row['receipt']['returns']) for row in rows),
                matched_complete=sum(row['receipt']['arm'] is not None for row in rows),
                decisions=sum(len(row['receipt']['decisions']) for row in rows))
    return info
