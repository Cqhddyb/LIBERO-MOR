"""Evaluator-side audit of a writer change inside a recorded action chunk.

A slice specifies a maximum length, not authorization to execute the rest of
an old plan. For a real policy, issue a fresh ticket and ask the new writer
for its own actions. Only a fixed-command equivalence test supplies both sides.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
from time import get_clock_info, perf_counter_ns

import numpy as np

if __package__:
    from .vla_diag_rua_deadline import CommandWindow, require
    from .vla_diag_rua_fixture import FixtureHybrid, HORIZON, HALF, PATHS, INPUTS, MAX_BLOCK, action_hash, validate
else:
    from vla_diag_rua_deadline import CommandWindow, require
    from vla_diag_rua_fixture import FixtureHybrid, HORIZON, HALF, PATHS, INPUTS, MAX_BLOCK, action_hash, validate

PROFILE = 'atlas-dual-replay-12x560-cut280-v1'
SOURCE = tuple(range(1,HORIZON+1,12))
LIMIT_NS = 120_000_000_000


@dataclass(frozen=True)
class Slice:
    query: int       # zero-based call index
    offset: int      # skip this many commands from the original call
    start: int       # number of confirmed physical ticks before the slice
    count: int
    writer: str


def split(query_ticks, horizon, cut, path):
    """One-based query ticks. Split at the first tick of a new grant, even with the same writer."""
    ticks = tuple(query_ticks)
    require(type(horizon) is type(cut) is int and 0<cut<horizon and path in PATHS, 'bad hand-back')
    require(ticks and ticks[0]==1 and all(type(x) is int and 1<=x<=horizon for x in ticks), 'bad query ticks')
    blocks = []
    for index,t in enumerate(ticks):
        first = t-1
        end = ticks[index+1]-1 if index+1<len(ticks) else horizon
        require(1<=end-first<=MAX_BLOCK, 'unordered or oversized source block')
        bounds = (first,cut,end) if first<cut<end else (first,end)
        for start,stop in zip(bounds,bounds[1:]):
            blocks.append(Slice(index,start-first,start,stop-start,'direct' if path[int(start>=cut)]=='D' else 'skill'))
    return tuple(blocks)


class DualReplayWindow(CommandWindow):
    """Reuse the 560-tick continuous meter, never the legacy 280-tick or pose path."""
    _host_type = FixtureHybrid


def dummy():
    return dict(zip(INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2)),strict=True))


def replay(tape,path,*,initial=None,step=None,instruction='Fixed-command transport audit'):
    """One trusted replay. A missing callback selects transport only; never count it as physics."""
    validate(tape)
    require((step is None and initial is None) or (callable(step) and initial is not None), 'incomplete backend')
    obs = dummy() if step is None else initial
    applied = []

    def advance(u):
        require(u.dtype==np.float32 and u.shape==(7,) and u.tobytes()==tape[len(applied)].tobytes(),
                'mismatched command before execution')
        applied.append(u.copy())
        return obs if step is None else step(u)

    blocks = split(SOURCE,HORIZON,HALF,path)
    # Some monotonic clocks have 15.625 ms resolution, coarser than a whole memory-only replay.
    require(get_clock_info('perf_counter').monotonic, 'single monotonic clock required')
    host = DualReplayWindow(instruction,obs,advance,budget=HORIZON,wall_ns=LIMIT_NS,clock=perf_counter_ns)
    receipts = []
    old = None
    for part in blocks:
        t,n = part.start,part.count
        require(t==host.tick==len(applied) and t==SOURCE[part.query]-1+part.offset, 'source or backend drift')
        ticket = host.issue(part.writer,n,frame=t)
        if t==HALF:
            # Replay an expired *capability*, not an action. It must not consume the new pending grant.
            require(old is not None and old!=ticket and host.status(old)==receipts[-1], 'lost old receipt')
            try:
                host.submit(old,tape[t:t+n].tolist())
            except ValueError:
                pass
            else:
                raise ValueError('previous writer can still act')
            require(host.tick==len(applied)==HALF and host.status(ticket)['status']=='waiting', 'consumed grant')
        reply = host.submit(ticket,tape[t:t+n].tolist())
        require(reply==host.status(ticket)==dict(writer=part.writer,start=t,requested=n,status='completed',
                acknowledged=n,executed=n,wall_reached=False), 'partial, unknown or late execution')
        receipts.append(reply)
        old = ticket
    status = host.availability()
    grants = host.grants
    expected = [dict(start=p.start,limit=p.start+p.count,end=p.start+p.count,reason='completed',
                     remaining=HORIZON-p.start-p.count,returned=True,physical_can_act=p.start+p.count<HORIZON)
                for p in blocks if p.writer=='skill']
    actual = np.stack(applied)
    require(grants==expected and not status['can_issue'] and not status['can_submit'] and
            status['physical_ticks_left']==0 and host.tick==HORIZON and 0<status['wall_ns_left']<LIMIT_NS and
            actual.tobytes()==tape.tobytes(), 'incorrect budget, grants or actions')
    return dict(path=path, ticks=len(actual), tickets=len(receipts), returned=len(grants),
                actionable=sum(v['physical_can_act'] for v in grants), stale_rejected=True,
                commands=action_hash(actual), prefix=action_hash(actual[:HALF]),
                split_head=action_hash(actual[276:280]), split_tail=action_hash(actual[280:288]),
                final=action_hash(actual[552:]), elapsed_ns=LIMIT_NS-status['wall_ns_left'])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--self-check',action='store_true')
    mode.add_argument('--tape',type=Path)
    a = p.parse_args()
    if a.self_check:
        src = np.linspace(-1,1,HORIZON*7,dtype=np.float32).reshape(HORIZON,7)
        src[279,3] = -0.
        src[280,3] = 0.
    else:
        src = np.load(a.tape,allow_pickle=False)
    print(json.dumps(dict(profile=PROFILE,physical_trials=0,paths=[replay(src,x) for x in PATHS]),indent=2))
