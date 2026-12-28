"""One immutable 280-tick history followed by a fresh skill OR a direct gripper-preserving hold.

Only the evaluation host may supply history or use this interface. The new skill sees current
policy observations and the original task, not the previous controller, history or its verdict.
"""
from time import perf_counter_ns

import numpy as np

if __package__:
    from . import vla_diag_rua_ordered as base
else:
    import vla_diag_rua_ordered as base

require, digest = base.require, base.digest
PROTOCOL = 'rua-reoffer-one-task-v1'
BRANCHES = ('hold','retry')


def schedule(branch,chunk):
    # The prefix is a read-only replay, not a second set of inference calls.
    require(branch in BRANCHES and type(chunk) is int and (chunk==10 or (branch=='retry' and chunk==12)),
            'unsupported continuation horizon')
    writer = 'skill' if branch=='retry' else 'direct'
    return ([(j,10,'skill') for j in range(0,280,10)] +
            [(j,min(chunk,560-j),writer) for j in range(280,560,chunk)])


def verify(wire,branch,prefix,*,chunk=10):
    steps = schedule(branch,chunk)
    require(branch in BRANCHES and set(wire)=={'prefix','commands','suffix','queries','grants','direct',
            'acknowledged','elapsed_ns','previous_grip','last_grip'} and wire['prefix']==prefix and
            all(base.valid(wire[k]) for k in ('prefix','commands','suffix','previous_grip','last_grip')) and
            type(wire['elapsed_ns']) is int and 0<wire['elapsed_ns']<base.WALL_NS and wire['acknowledged']==560,
            'unbound control or wall deadline')
    calls = steps[28:] if branch=='retry' else []
    require((wire['grants'],wire['direct'],len(wire['queries']))==(28+len(calls),len(steps)-28-len(calls),len(calls)) and
            (calls or wire['previous_grip']==wire['last_grip']),'incorrect writer or hold')
    fields = {'frame','input','output','applied'}
    if chunk==12:
        fields.update(('size','native'))
    for (frame,n,_),q in zip(calls,wire['queries'],strict=True):
        require(set(q)==fields and type(q['frame']) is int and q['frame']==frame and
                base.valid(q['input']) and base.valid(q['output']) and q['output']==q['applied'],
                'different replan schedule or output')
        if chunk==12:
            require(type(q['size']) is int and q['size']==n and base.valid(q['native']) and
                    (q['native']==q['output'])==(n==chunk),'unaccounted native tail')


def execute(instruction,obs,step,history,branch,on_return,predict=None,*,clock=perf_counter_ns,chunk=10):
    """step accepts one float32 command. on_return must validate the state before any continuation."""
    require(branch in BRANCHES and callable(on_return) and (callable(predict) if branch=='retry' else predict is None)
            and isinstance(history,np.ndarray) and history.dtype==np.float32 and history.shape==(280,7)
            and np.isfinite(history).all() and np.max(np.abs(history))<=1,'invalid history or skill')
    steps = schedule(branch,chunk)
    key = digest(history)
    sent,queries = [],[]
    hold = np.zeros((10,7),dtype=np.float32)
    hold[:,6] = history[-1,6]
    def advance(u):
        nonlocal obs
        require(u.dtype==np.float32 and u.shape==(7,) and u.tobytes()==block[len(sent)-frame].tobytes(),
                'changed command in transit')
        sent.append(u.copy())
        obs = step(u)
        return obs
    host = base.FixtureCommandWindow(instruction,obs,advance,budget=560,wall_ns=base.WALL_NS,clock=clock)
    for frame,n,writer in steps:
        if frame==280:
            require(digest(np.stack(sent))==key,'prefix drift')
            on_return()
        ticket = host.issue(writer,n,frame=frame)
        if frame<280:
            block = history[frame:frame+10]
        elif branch=='hold':
            block = hold
        else:
            stamp,block = predict(obs,instruction)
            require(base.valid(stamp) and isinstance(block,np.ndarray) and block.shape==(chunk,7) and
                    block.dtype==np.float32 and np.isfinite(block).all() and np.max(abs(block))<=1,'bad response')
            q = dict(frame=frame,input=stamp,output=digest(block[:n]))
            if chunk==12:
                q.update(size=n,native=digest(block))
            queries.append(q)
            block = block[:n]
        r = host.submit(ticket,block.tolist())
        require(r==host.status(ticket)==dict(writer=writer,start=frame,requested=n,executed=n,acknowledged=n,
                status='completed',wall_reached=False) and len(sent)==host.tick==frame+n,'unconfirmed command')
        if frame>=280 and branch=='retry':
            queries[-1]['applied'] = digest(np.stack(sent[-n:]))
    status = host.availability()
    require(not status['can_issue'] and not status['can_submit'] and status['physical_ticks_left']==0
            and host.grants==base.grants(steps,560),'budget or ownership changed')
    tape = np.stack(sent)
    if branch=='hold':
        require(tape[280:].tobytes()==28*hold.tobytes(),'hold changed')
    wire = dict(prefix=digest(tape[:280]),commands=digest(tape),suffix=digest(tape[280:]),queries=queries,
                grants=len(host.grants),direct=len(steps)-len(host.grants),acknowledged=len(sent),
                elapsed_ns=base.WALL_NS-status['wall_ns_left'],previous_grip=digest(tape[279:280,6]),
                last_grip=digest(tape[-1:,6]))
    verify(wire,branch,key,chunk=chunk)
    return tape,wire
