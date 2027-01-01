"""Organizer-only 438/464 clock calibration. No launcher, policy input or retry authority.

Caller owns the one-use grant, permanent ledger, version and resource gates, child
supervisor, manual stop, storage isolation, timeouts, and off-repo evidence storage.
"""
from contextlib import contextmanager
import gc
import os
from threading import Timer
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from calibration465 import ARMS, pin, require, match, score, lift, static
from pipes465 import bridge
import proof465 as proof
import read465 as reader


def isolate(worlds):
    for get in (lambda w:w.cap.m.m, lambda w:w.cap.m.d, lambda w:w.cap.m.env.env.robots[0].controller,
                lambda w:w.cameras.inner.renderer, lambda w:w.cameras.inner.renderer._gl_context):
        resources = [get(w) for w in worlds.values()]
        require(all(x is not None for x in resources) and len(set(map(id,resources)))==len(worlds),'shared physical context')


def session(start,role,reg,summary,source,labels,tapes,private,ledger,guard,check,submit):
    """Only for an already reserved calibration. Never attach an untrusted participant."""
    check()
    private.mkdir(mode=0o700)
    measured,worlds = {},{}
    factory = bridge.opener(start,role,reg,private,ledger,measured,guard)
    @contextmanager
    def open_world(arm,key):
        check()
        with factory(arm,key) as w:
            worlds[arm] = w
            isolate(worlds)
            if len(worlds)<len(ARMS):
                yield w
            else:
                # The actual limit is enforced on each operation by match.execute.
                # Bound a *hung* driver outside that check; never allow a retry.
                timer = Timer(match.LIMIT_NS/1e9+5,lambda:os._exit(71))
                timer.daemon = True
                timer.start()
                try:
                    yield w
                finally:
                    timer.cancel()
    with proof.connected(reg,worlds,labels,tapes,ledger,check) as workers:
        trace = match.execute(reg,pin(reg),labels[role],open_world,workers,ledger,guard)
    worlds.clear()
    gc.collect()
    lift.save(private/'control.json',trace)
    timing = match.audit(reg,trace)
    calls = proof.audit_wire(ledger.root,role,reg,trace,labels[role],tapes[role])
    print('measured',role,len(calls),timing['wall_ns'],flush=True)
    session = dict(control=trace,physical={a:dict(primary=m) for a,m in measured.items()})
    reader.crossing(role,reg,summary,source,session,timing)
    for arm in ARMS:
        check()
        unit = bridge.independent(start,role,reg,arm,measured[arm],private,ledger,submit,check)
        score.check_physics(start,role,reg,arm,unit,trace)
        lift.save(private/reg['trials'][arm]/'verified.json',unit)
        proof.audit_trial(ledger.root,private,start,role,reg,arm,tapes[role],unit)
        session['physical'][arm] = unit
        print('verified',role,arm,flush=True)
    return session


def verify_private(ledger,private,ev,seal,labels,tapes):
    start,units,spec = reader.locked()
    summary = reader.verify(ev,seal)
    keys = static(spec['plan'])
    for i,(reg,session) in enumerate(zip(spec['plan']['jobs'],ev['sessions'],strict=True)):
        folder = private/str(i)
        trace = session['control']
        require(lift.read(folder/'control.json')==trace,'private trace mismatch')
        spent = proof.audit_wire(ledger.root,i,reg,trace,labels[i],tapes[i])
        keys.extend(sorted(spent))
        for arm in ARMS:
            proof.audit_trial(ledger.root,folder,start,i,reg,arm,tapes[i],session['physical'][arm])
    require(len(set(keys))==len(keys)==61+sum(r['actual_calls'] for r in summary['pairs']),'unbound claims')
    return summary,keys
