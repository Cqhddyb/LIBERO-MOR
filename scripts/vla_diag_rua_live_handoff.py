"""Online writer-path control: ask the policy again at hand-back, never reuse another grant's tail.

The caller is the trusted evaluator. Give the policy data only, not the window, ticket,
branch label, simulator or this callback. One worker reset per arm, outside this loop.
"""
from __future__ import annotations

from hashlib import sha256
from time import perf_counter_ns

import numpy as np

if __package__:
    from .vla_diag_rua_deadline import CommandWindow, require
else:
    from vla_diag_rua_deadline import CommandWindow, require

PROTOCOL = 'rua-learned-paired-osc-v1'
WALL_NS = 120_000_000_000
ARMS = (('DD',140),('SD',140),('DD',145),('SD',145))


def blocks(path,cut,*,ticks=280,chunk=10):
    """Zero-based frame, exact allowance, and writer; the next query uses the new frame."""
    require(path in ('DD','SD') and all(type(x) is int for x in (cut,ticks,chunk)) and
            0<cut<ticks<=280 and 1<=chunk<=20,'unsupported path or interval')
    return [(t,min(chunk,end-t),'skill' if writer=='S' else 'direct')
            for start,end,writer in ((0,cut,path[0]),(cut,ticks,path[1])) for t in range(start,end,chunk)]


def grants(schedule,ticks=280):
    return [dict(start=t,limit=t+n,end=t+n,reason='completed',remaining=ticks-t-n,
                 returned=True,physical_can_act=t+n<ticks) for t,n,w in schedule if w=='skill']


def digest(values):
    return sha256(values.astype('<f4',copy=False).tobytes()).hexdigest()


def execute(path,cut,instruction,initial,step,predict,*,ticks=280,chunk=10,wall_ns=WALL_NS,clock=perf_counter_ns):
    """predict(raw) -> (input packet digest, float32 commands); step -> fresh observation.

    Both callbacks run on the evaluator side. A caller must persist the episode reservation
    *before* entry and must not retry on an exception or an uncertain acknowledgement.
    Returns the private applied tape and a shareable transport receipt, not a task verdict.
    """
    schedule = blocks(path,cut,ticks=ticks,chunk=chunk)
    obs = initial
    applied,queries = [],[]

    def advance(u):
        nonlocal obs
        require(u.shape==(7,) and u.dtype==np.float32 and
                u.tobytes()==command[len(applied)-frame].tobytes(),'request changed in transport')
        applied.append(u.copy())
        obs = step(u)
        return obs

    host = CommandWindow(instruction,initial,advance,budget=ticks,wall_ns=wall_ns,clock=clock)
    for frame,n,writer in schedule:
        require(host.tick==len(applied)==frame,'out-of-order observation')
        ticket = host.issue(writer,n,frame=frame)
        packet,command = predict(obs)
        require(type(packet) is str and len(packet)==64 and all(k in '0123456789abcdef' for k in packet) and
                isinstance(command,np.ndarray) and command.shape==(chunk,7) and command.dtype==np.float32 and
                np.isfinite(command).all() and abs(command).max()<=1,'invalid input stamp or policy response')
        full,used = digest(command),digest(command[:n])
        response = host.submit(ticket,command[:n].tolist())
        require(response==host.status(ticket)==dict(writer=writer,start=frame,requested=n,status='completed',
                acknowledged=n,executed=n,wall_reached=False),'truncated or late block')
        queries.append(dict(frame=frame,writer=writer,count=n,packet=packet,output=full,sent=used))
    status = host.availability()
    events = host.grants
    require(host.tick==len(applied)==ticks and events==grants(schedule,ticks) and
            not status['can_issue'] and not status['can_submit'] and status['physical_ticks_left']==0 and
            0<status['wall_ns_left']<wall_ns,'wrong grant, clock or action budget')
    tape = np.stack(applied)
    return tape,dict(path=path,cut=cut,ticks=ticks,chunk=chunk,queries=queries,returned=len(events),
                     actionable=sum(e['physical_can_act'] for e in events),
                     acknowledged=len(applied),elapsed_ns=wall_ns-status['wall_ns_left'],
                     commands=digest(tape),until_cut=digest(tape[:cut]))
