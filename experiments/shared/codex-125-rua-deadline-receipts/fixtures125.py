"""Deterministic controller fixtures; no policy, network, or simulator required."""
from __future__ import annotations

from pathlib import Path
import sys
from threading import Thread

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
from vla_diag_rua_deadline import CommandWindow, VERSION, require
from vla_diag_rua_hybrid import Frames, INPUTS

WRITERS = ('direct','skill')
PHYSICAL = ('normal','lost_ack','late','cut')
CASES = PHYSICAL+('sensor','last','exception','missing','malformed','concurrent')


class Clock:
    time = 0

    def __call__(self):
        return self.time


def actions():
    # Exactly representable binary fractions, asymmetric in position, axes and time.
    return [[(i-10)/512,(10-i)/1024,1/64,0.,(i%3-1)/128,-1/256,-1.] for i in range(20)]


def obs():
    return dict(zip(INPUTS[2:],(np.zeros(3),np.array([0.,0.,0.,1.]),np.zeros(2)),strict=True))


def reject(call):
    try:
        call()
    except ValueError:
        return
    raise AssertionError('forbidden dispatch succeeded')


def exercise(writer,case,initial,advance):
    require(writer in WRITERS and case in CASES,'unknown arm')
    clock = Clock()
    limit = dict(cut=7,last=20).get(case,30)
    stream = actions()
    calls,duplicates = [],[]

    def capture(_):
        clock.time = limit
        return np.zeros((256,256,3),np.uint8)

    def step(u):
        calls.append(u.tolist())
        clock.time += 1
        if case=='exception' and len(calls)==4:
            raise RuntimeError('uncertain simulated acknowledgement')
        if case=='concurrent' and len(calls)==1:
            def conflict():
                reject(lambda:session.submit(ticket,stream))
                duplicates.append(True)
            other = Thread(target=conflict)
            other.start()
            other.join(timeout=5)
            require(not other.is_alive() and duplicates==[True],'concurrent send admitted or hung')
        return advance(u)

    frames = Frames(capture,lambda t,c,p,a:a,version='budget',permissions={'public':['front']})
    session = CommandWindow('Controller check',initial,step,budget=20,wall_ns=limit,clock=clock,frames=frames)
    ticket = session.issue(writer,20,frame=0)
    if case=='late':
        clock.time = limit
    if case=='sensor':
        reject(lambda:session.read('front',frame=0,profile='public'))
    if case=='malformed':
        stream[-1][-1] = 1.25
    delivered = None
    try:
        if case=='missing':
            delivered = session.abandon(ticket)
        elif case=='lost_ack':
            session.submit(ticket,stream)  # Intentionally discard the delivered response.
        else:
            delivered = session.submit(ticket,stream)
    except RuntimeError as error:
        require(case=='exception' and str(error)=='uncertain simulated acknowledgement','unexpected exception')
    info = session.status(ticket)
    if case not in ('lost_ack','exception'):
        require(delivered==info,'delivery disagrees with lookup')
    reject(lambda:session.submit(ticket,stream))
    reject(lambda:session.issue('direct',1,frame=session.tick))
    require(session.status(ticket)==info and calls==actions()[:len(calls)],'repeated or substituted commands')
    data = dict(writer=writer,case=case,calls=len(calls),tick=session.tick,receipt=info,grants=session.grants,
                conflicts=len(duplicates),captures=frames.captures,availability=session.availability())
    require(data==expected(writer,case),'unexpected boundary, state or owner')
    return data


def expected(writer,case):
    count = dict(late=0,sensor=0,cut=7,exception=3,missing=0,malformed=0).get(case,20)
    status = dict(late='expired',sensor='expired',cut='expired',exception='unknown',missing='not_received',
                  malformed='invalid').get(case,'completed')
    failed = case=='exception'
    grants = []
    if writer=='skill' and count:
        reason = dict(exception='unknown',cut='timeout').get(case,'completed')
        grants.append(dict(start=0,end=count,limit=20,reason=reason,returned=not failed,
                           remaining=20-count,physical_can_act=case=='cut'))
    left = dict(late=0,sensor=0,cut=0,last=0,exception=26,missing=30,malformed=30).get(case,10)
    return dict(writer=writer,case=case,calls=4 if failed else count,tick=count,grants=grants,
                conflicts=int(case=='concurrent'),captures=int(case=='sensor'),
                availability=dict(physical_ticks_left=20-count,wall_ns_left=left,can_issue=False,can_submit=False),
                receipt=dict(writer=writer,start=0,requested=20,acknowledged=count,executed=None if failed else count,
                             wall_reached=None if failed else case in ('cut','late','sensor','last'),status=status))


def synthetic():
    return [exercise(w,c,obs(),lambda u:obs()) for w in WRITERS for c in CASES]


if __name__=='__main__':
    data = synthetic()
    print(VERSION,len(data),'cases,',sum(x['calls'] for x in data),'callback entries')
