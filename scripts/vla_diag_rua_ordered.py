"""Trusted two-skill host. One uninterrupted world and deadline, never a reset at hand-back."""
from __future__ import annotations

from hashlib import sha256
from time import perf_counter_ns

import numpy as np

if __package__:
    from .vla_diag_rua_fixture import FixtureCommandWindow, HALF, HORIZON, require
    from .vla_diag_rua_live_handoff import digest, grants
else:
    from vla_diag_rua_fixture import FixtureCommandWindow, HALF, HORIZON, require
    from vla_diag_rua_live_handoff import digest, grants

PROTOCOL = 'rua-two-skills-live-v1'
WALL_NS = 180_000_000_000
CHUNK = 10
SCHEDULE = tuple((i,CHUNK,'skill') for i in range(0,HORIZON,CHUNK))


def prompts(texts):
    require(type(texts) in (tuple,list) and len(texts)==2 and all(type(x) is str and x.strip() for x in texts)
            and texts[0]!=texts[1], 'need two distinct subinstructions')
    return [sha256(x.encode()).hexdigest() for x in texts]


def valid(x):
    return type(x) is str and len(x)==64 and all(c in '0123456789abcdef' for c in x)


def verify(record,texts):
    pins = prompts(texts)
    require(set(record)=={'protocol','elapsed_ns','queries','commands','prefix','returned','actionable','ticks'} and
            record['protocol']==PROTOCOL and record['ticks']==HORIZON and
            record['returned']==len(SCHEDULE) and record['actionable']==len(SCHEDULE)-1 and
            type(record['elapsed_ns']) is int and 0<record['elapsed_ns']<WALL_NS and
            valid(record['commands']) and valid(record['prefix']), 'unconfirmed return or malformed clock')
    for q,(frame,n,_) in zip(record['queries'],SCHEDULE,strict=True):
        require(set(q)=={'frame','size','prompt','input','output','applied'} and type(q['frame']) is int and
                (q['frame'],q['size'],q['prompt'])==(frame,n,pins[frame//HALF]) and
                valid(q['input']) and valid(q['output']) and q['output']==q['applied'], 'unbound or altered command')


def execute(instruction,texts,initial,step,predict,*,clock=perf_counter_ns):
    """Host callbacks: step(u) -> fresh raw obs; predict(obs, subinstruction) -> packet id, float32[10,7].

    Filter observations inside the trusted predict callback. Only the resulting data packet goes to
    the worker. Reserve the episode before entry. A failed or uncertain write must not be reissued.
    """
    pins = prompts(texts)
    obs = initial
    tape,queries = [],[]

    def advance(u):
        nonlocal obs
        require(u.dtype==np.float32 and u.shape==(7,) and u.tobytes()==block[len(tape)-frame].tobytes(),
                'changed seven-channel command')
        tape.append(u.copy())
        obs = step(u)
        return obs

    host = FixtureCommandWindow(instruction,initial,advance,budget=HORIZON,wall_ns=WALL_NS,clock=clock)
    for frame,n,writer in SCHEDULE:
        require(host.tick==len(tape)==frame,'unexpected physical time')
        ticket = host.issue(writer,n,frame=frame)
        k = frame//HALF
        packet,block = predict(obs,texts[k])
        require(valid(packet) and isinstance(block,np.ndarray) and block.shape==(n,7) and
                block.dtype==np.float32 and np.isfinite(block).all() and abs(block).max()<=1,'bad learned output')
        sent = digest(block)
        status = host.submit(ticket,block.tolist())
        require(status==host.status(ticket)==dict(writer=writer,start=frame,requested=n,status='completed',
                acknowledged=n,executed=n,wall_reached=False),'truncated, late or unknown command')
        queries.append(dict(frame=frame,size=n,prompt=pins[k],input=packet,output=sent,applied=digest(np.stack(tape[frame:]))))
    events = host.grants
    state = host.availability()
    require(host.tick==len(tape)==HORIZON and events==grants(SCHEDULE,HORIZON) and
            not state['can_issue'] and not state['can_submit'] and state['physical_ticks_left']==0,
            'clock or ownership mismatch')
    actions = np.stack(tape)
    doc = dict(protocol=PROTOCOL,elapsed_ns=WALL_NS-state['wall_ns_left'],queries=queries,
               commands=digest(actions),prefix=digest(actions[:HALF]),returned=len(events),
               actionable=sum(e['physical_can_act'] for e in events),ticks=host.tick)
    verify(doc,texts)
    return actions,doc
