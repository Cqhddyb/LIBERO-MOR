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


def verify(wire,branch,prefix):
    require(branch in BRANCHES and set(wire)=={'prefix','commands','suffix','queries','grants','direct',
            'acknowledged','elapsed_ns','previous_grip','last_grip'} and wire['prefix']==prefix and
            all(base.valid(wire[k]) for k in ('prefix','commands','suffix','previous_grip','last_grip')) and
            type(wire['elapsed_ns']) is int and 0<wire['elapsed_ns']<base.WALL_NS and wire['acknowledged']==560,
            'unbound control or wall deadline')
    calls = 28 if branch=='retry' else 0
    require((wire['grants'],wire['direct'],len(wire['queries']))==(28+calls,28-calls,calls) and
            (calls or wire['previous_grip']==wire['last_grip']),'incorrect writer or hold')
    for j,q in enumerate(wire['queries']):
        require(set(q)=={'frame','input','output','applied'} and q['frame']==280+10*j and
                base.valid(q['input']) and base.valid(q['output']) and q['output']==q['applied'],
                'different replan schedule or output')


def execute(instruction,obs,step,history,branch,on_return,predict=None,*,clock=perf_counter_ns):
    """step accepts one float32 command. on_return must validate the state before any continuation."""
    require(branch in BRANCHES and callable(on_return) and (callable(predict) if branch=='retry' else predict is None)
            and isinstance(history,np.ndarray) and history.dtype==np.float32 and history.shape==(280,7)
            and np.isfinite(history).all() and np.max(np.abs(history))<=1,'invalid history or skill')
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
    schedule = []
    for frame in range(0,560,10):
        if frame==280:
            require(digest(np.stack(sent))==key,'prefix drift')
            on_return()
        writer = 'direct' if frame>=280 and branch=='hold' else 'skill'
        schedule.append((frame,10,writer))
        ticket = host.issue(writer,10,frame=frame)
        if frame<280:
            block = history[frame:frame+10]
        elif branch=='hold':
            block = hold
        else:
            stamp,block = predict(obs,instruction)
            require(base.valid(stamp) and isinstance(block,np.ndarray) and block.shape==(10,7) and
                    block.dtype==np.float32 and np.isfinite(block).all() and np.max(abs(block))<=1,'bad response')
            queries.append(dict(frame=frame,input=stamp,output=digest(block)))
        r = host.submit(ticket,block.tolist())
        require(r==host.status(ticket)==dict(writer=writer,start=frame,requested=10,executed=10,acknowledged=10,
                status='completed',wall_reached=False) and len(sent)==host.tick==frame+10,'unconfirmed command')
        if frame>=280 and branch=='retry':
            queries[-1]['applied'] = digest(np.stack(sent[-10:]))
    status = host.availability()
    require(not status['can_issue'] and not status['can_submit'] and status['physical_ticks_left']==0
            and host.grants==base.grants(schedule,560),'budget or ownership changed')
    tape = np.stack(sent)
    if branch=='hold':
        require(tape[280:].tobytes()==28*hold.tobytes(),'hold changed')
    wire = dict(prefix=digest(tape[:280]),commands=digest(tape),suffix=digest(tape[280:]),queries=queries,
                grants=len(host.grants),direct=56-len(host.grants),acknowledged=len(sent),
                elapsed_ns=base.WALL_NS-status['wall_ns_left'],previous_grip=digest(tape[279:280,6]),
                last_grip=digest(tape[-1:,6]))
    verify(wire,branch,key)
    return tape,wire
