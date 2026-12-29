"""Trusted RUA host. Compare continuing a fixed skill with returning to a direct hold.

No controller access to the task judge. The separate privileged reference
must not be used as an agent or a stopping rule for scoring submissions.
"""
from math import isfinite
import numpy as np

if __package__:
    from .vla_diag_rua_hybrid import Hybrid
else:
    from vla_diag_rua_hybrid import Hybrid

N = 280
MODES = ('command','privileged')


def require(ok,message):
    if not ok:
        raise ValueError(message)


class Opening:
    """One decision per acknowledged gripper command. No contact/state signal."""
    def __init__(self):
        self.closed = False
        self.run = 0
        self.done = False

    def observe(self,value):
        require(not self.done and type(value) in (float,int) and isfinite(value) and -1<=value<=1,'bad gripper stream')
        advances = value<0 if self.closed else value>0
        self.run = self.run+1 if advances else 0
        if self.run==3:
            self.done = self.closed
            self.closed = True
            self.run = 0
        return self.done


def validate(tape):
    require(isinstance(tape,np.ndarray) and tape.shape==(N,7) and tape.dtype==np.dtype('<f4')
            and np.isfinite(tape).all() and np.abs(tape).max()<=1,'bad continuous command tape')


def trigger(tape):
    validate(tape)
    rule = Opening()
    return next((i for i,v in enumerate(tape[:,6],1) if rule.observe(float(v))),None)


def hold(tape,after):
    validate(tape)
    require(after is None or (type(after) is int and 1<=after<=N),'invalid stop')
    result = tape.copy()
    if after is not None:
        result[after:,:6] = 0
        result[after:,6] = tape[after-1,6]
    return result


def expected(tick):
    require(type(tick) is int and 0<tick<N,'not an early return')
    return dict(start=0,limit=N,end=tick,remaining=N-tick,reason='completed',returned=True,can_act=True)


def drive(text,initial,step,tape,*,privileged=None,host_factory=Hybrid):
    """Execute an *early* branch only. Caller admits and verifies the tape separately.

    The optional no-argument function is the private evaluator's timing control,
    never a signal to the command-only rule. It fires after the current tick.
    """
    validate(tape)
    host = host_factory(text,initial,step,budget=N)
    rule = Opening()
    with host.delegate(N,frame=0) as lease:
        for t,cmd in enumerate(tape,1):
            receipt = host.submit([cmd.tolist()],frame=t-1,lease=lease)
            require(receipt==dict(start=t-1,end=t,remaining=N-t,writer='skill') and host.tick==t,'skill receipt')
            done = rule.observe(float(cmd[6])) if privileged is None else privileged()
            require(type(done) is bool,'invalid trigger')
            if done:
                require(t<N,'no tail: reuse historical outcome')
                host.release(lease,'completed')
                break
        else:
            raise ValueError('no trigger: reuse historical outcome')
    require(host.events==[expected(t)] and host.owner=='direct' and host.remaining==N-t,'incorrect hand-back')
    direct = [0.0]*6+[float(cmd[6])]
    try:
        host.submit([direct],frame=t,lease=lease)
    except ValueError:
        require(host.tick==t and host.owner=='direct' and host.remaining==N-t,'rejected write had effects')
    else:
        raise ValueError('expired grant accepted')
    for tick in range(t,N):
        receipt = host.submit([direct.copy()],frame=tick)
        require(receipt==dict(start=tick,end=tick+1,remaining=N-tick-1,writer='direct') and
                host.tick==tick+1,'direct receipt')
    require(host.owner=='closed' and host.remaining==0 and host.events==[expected(t)],'incomplete episode')
    return dict(event=host.events[0],stale_refused=True,skill=t,direct=N-t)
