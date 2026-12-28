"""Fixed same-prefix control for an evaluator. A zero increment does not freeze the simulator."""
from time import perf_counter_ns

import numpy as np

if __package__:
    from . import vla_diag_rua_ordered as base
else:
    import vla_diag_rua_ordered as base

require = base.require
PROTOCOL = 'rua-paired-direct-hold-280-v1'


def hold(commands,full,prefix):
    require(isinstance(commands,np.ndarray) and commands.dtype==np.float32 and commands.shape==(560,7) and
            np.isfinite(commands).all() and np.max(np.abs(commands))<=1 and
            base.digest(commands)==full and base.digest(commands[:280])==prefix,'not the original command tape')
    fixed = np.zeros_like(commands)
    fixed[:280] = commands[:280]
    fixed[280:,6] = commands[279,6]
    require(not np.array_equal(fixed,commands),'already measured this physical intervention')
    return fixed


def execute(instruction,obs,step,tape,*,clock=perf_counter_ns):
    require(isinstance(tape,np.ndarray) and tape.dtype==np.float32 and tape.shape==(560,7) and
            np.isfinite(tape).all() and np.max(abs(tape))<=1 and not np.any(tape[280:,:6]) and
            tape[280:,6].tobytes()==tape[279,6].tobytes()*280,'not a fixed-gripper zero-increment suffix')
    sent = []
    def advance(u):
        require(u.dtype==np.float32 and u.shape==(7,) and u.tobytes()==tape[len(sent)].tobytes(),
                'wrong physical command')
        sent.append(u.copy())
        return step(u)
    host = base.FixtureCommandWindow(instruction,obs,advance,budget=560,wall_ns=base.WALL_NS,clock=clock)
    for t,n,_ in base.SCHEDULE:
        writer = 'skill' if t<280 else 'direct'
        key = host.issue(writer,n,frame=t)
        receipt = host.submit(key,tape[t:t+n].tolist())
        require(receipt==host.status(key)==dict(writer=writer,start=t,requested=10,executed=10,acknowledged=10,
                status='completed',wall_reached=False) and len(sent)==host.tick==t+10,'uncertain block')
    status = host.availability()
    require(not status['can_issue'] and not status['can_submit'] and status['physical_ticks_left']==0 and
            host.grants==base.grants(base.SCHEDULE[:28],560) and 0<status['wall_ns_left']<base.WALL_NS,
            'handover or wall deadline drift')
    actual = np.stack(sent)
    return dict(confirmed=len(actual),grants=len(host.grants),direct_blocks=28,elapsed_ns=base.WALL_NS-status['wall_ns_left'],
                commands=base.digest(actual),prefix=base.digest(actual[:280]),suffix=base.digest(actual[280:]),
                previous_grip=base.digest(actual[279:280,6]),held_grip=base.digest(actual[-1:,6]))
