"""Hybrid host conformance under ambiguous per-tick acknowledgement.

Only run in a fresh synthetic fixture or an isolated simulator. Never inject a
fault into a real robot. The evaluator keeps a separate motion witness; the
host must not consult it or the injection side when reporting an admission.
"""
from hashlib import sha256
import json

import numpy as np

if __package__:
    from .vla_diag_rua_deadline import CommandWindow, require
    from .vla_diag_rua_hybrid import INPUTS
else:
    from vla_diag_rua_deadline import CommandWindow, require
    from vla_diag_rua_hybrid import INPUTS

PROFILE = 'rua-inflight-confirmation-v1'
WRITERS = ('direct','skill')
SIDES = ('before','after')


class UnconfirmedStep(RuntimeError):
    """The same message on both sides of the simulator call."""


def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def commands():
    # Dyadic normalized OSC increments, continuous grip, and both signs of zero.
    return np.array([[(i-9)/256,(10-i)/512,1/32,(i%5-2)/128,(i%3-1)/128,-1/128,
                      (-.875,-.125,-0.,0.,.0625)[i%5]] for i in range(20)],dtype='<f4')


def cases(positions):
    return [(w,side,k) for w in WRITERS for k in positions for side in SIDES]+[(w,'outer',None) for w in WRITERS]


def validate(writer,side,k):
    require(type(writer) is str and writer in WRITERS and type(side) is str and
            ((side=='outer' and k is None) or (side in SIDES and type(k) is int and 1<=k<=12)),
            'unregistered writer, injection or position')


def expected(writer,side,k):
    """Expected observations of the trusted host, never the private side-effect count."""
    validate(writer,side,k)
    done = side=='outer'
    count = 12 if done else k-1
    tick = count+4
    event = dict(start=4,limit=16,end=tick,remaining=20-tick,reason='completed' if done else 'unknown',
                 returned=done,physical_can_act=done)
    return dict(receipt=dict(writer=writer,start=4,requested=12,acknowledged=count,
                             status='completed' if done else 'unknown',executed=12 if done else None,
                             wall_reached=False if done else None),
                callback_entries=12 if done else k,grants=[event] if writer=='skill' else [],
                can_continue=done,confirmed_at_check=tick,confirmed_final=20 if done else tick)


def exercise(writer,side,k,initial,advance,*,factory=CommandWindow):
    """Make exactly one test submission. Read the original ticket; never replay it."""
    validate(writer,side,k)
    tape = commands()
    entered,applied = [],[]

    def callback(u):
        i = len(entered)
        require(i<len(tape) and u.shape==(7,) and u.dtype==np.float32 and u.tobytes()==tape[i].tobytes(),
                'changed or duplicated command')
        entered.append(i)
        fault = side in SIDES and i==3+k
        if fault and side=='before':
            raise UnconfirmedStep('missing step acknowledgement')
        obs = advance(u.copy())
        applied.append(u.tobytes())
        if fault:
            raise UnconfirmedStep('missing step acknowledgement')
        return obs

    # Deliberately fixed virtual time. We are not testing a wall deadline here.
    host = factory('continuous transport fixture',initial,callback,budget=20,wall_ns=100,clock=lambda:0)
    prefix = host.issue('direct',4,frame=0)
    require(host.submit(prefix,tape[:4].tolist())['executed']==4 and host.tick==4,'initial writer')
    ticket = host.issue(writer,12,frame=4)
    require(ticket!=prefix,'reused ticket')
    try:
        host.submit(ticket,tape[4:16].tolist())  # discard the outer reply, including on normal completion
    except UnconfirmedStep:
        require(side in SIDES,'unexpected loss')
    else:
        require(side=='outer','swallowed callback failure')
    status = host.status(ticket)
    at = host.tick
    availability = host.availability()
    require(availability['can_submit'] is False and availability['physical_ticks_left']==20-at,'pending or tick drift')
    seen = dict(receipt=status,callback_entries=len(entered)-4,grants=host.grants,
                can_continue=availability['can_issue'],confirmed_at_check=at)
    spec = expected(writer,side,k)
    require(canonical(seen)==canonical({n:v for n,v in spec.items() if n!='confirmed_final'}),
            'invalid receipt, permission or hand-back')
    if status['status']=='completed':
        # Only a new command, and only after a positive status lookup.
        last = host.issue('direct',4,frame=16)
        require(last not in (prefix,ticket) and host.submit(last,tape[16:].tolist())['executed']==4,'direct suffix')
    seen['confirmed_final'] = host.tick
    require(canonical(seen)==canonical(spec) and canonical(host.status(ticket))==canonical(spec['receipt'])
            and host.availability()['can_issue'] is False,'mutable receipt or reopened episode')
    n = 20 if side=='outer' else 3+k+int(side=='after')
    require(len(applied)==n and b''.join(applied)==tape[:n].tobytes(),'unexpected physical prefix')
    return dict(host=seen,witness=dict(ticks=n,commands=sha256(b''.join(applied)).hexdigest()))


def self_check(factory=CommandWindow):
    obs = dict(zip(INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2)),strict=True))
    records = {}
    for w,side,k in cases(range(1,13)):
        records[w,side,k] = exercise(w,side,k,obs,lambda u:obs,factory=factory)
    for w in WRITERS:
        for i in range(1,13):
            a,b = [records[w,s,i] for s in SIDES]
            require(a['host']==b['host'] and b['witness']['ticks']==a['witness']['ticks']+1,'injection mismatch')
    return dict(profile=PROFILE,synthetic_cases=len(records),ambiguous_pairs=24,outer_ack_controls=2,
                digest=sha256(canonical(list(records.values()))).hexdigest(),physics_runs=0,policy_calls=0)


if __name__=='__main__':
    print(json.dumps(self_check(),sort_keys=True))
