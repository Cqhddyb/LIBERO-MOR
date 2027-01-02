"""One-shot live carry hand-back. Participant-side tool + action checks, no engine imports.

The tool consumes exactly two public robot0_eef_pos observations. No object state,
contact truth, axis, task identifier, intervention dose or verdict is an input.
"""
from math import isfinite, isqrt
import struct

if __package__:
    from . import vla_diag_rua_carry_compensation as prior
else:
    import vla_diag_rua_carry_compensation as prior

VERSION = 'late-carry-live-tool-v1'
START = 132
READ = (125, 146)
LIMIT = 65_000
need, sha = prior.need, prior.sha


def hand_um(samples):
    """Norm of the endpoint difference in the horizontal plane, not path length.

    Round each public float32 coordinate to micrometres, then the norm to the
    nearest micrometre. Do not project onto a privileged object-to-object axis.
    """
    need(type(samples) is bytes and len(samples) == 24, 'two XYZ float32 observations required')
    values = struct.unpack('<6f', samples)
    need(all(isfinite(v) and abs(v) <= 10 for v in values), 'invalid observed position')
    x, y, _, u, v, _ = (round(a*1_000_000) for a in values)
    d2 = (x-u)**2+(y-v)**2
    n = isqrt(d2)
    return n+(d2 > n*n+n)


def question(text, positive, um=None):
    message = prior.prompt(text, positive)
    if um is None:
        return message
    need(type(um) is int and 0 <= um <= 28_284_272, 'invalid displacement')
    line = ('Gripper tool: horizontal straight-line displacement of the gripper since the '
            f'first image = {um//1000}.{um%1000:03d} millimeters. This measures the gripper, not the object.')
    left, mark, right = message.rpartition('\nStatement: ')
    need(bool(mark), 'wrong task format')
    return left+'\n'+line+mark+right


def intervene(raw, lost, patch, *, received=None):
    """Only the onset moves. Preserve the original rescue skill and every other actuator."""
    need(type(raw) is bytes and len(raw) == 280*28 and type(lost) is int and lost in prior.LOSSES and
         type(patch) is bool and all(abs(x) <= 1 for x, in struct.iter_unpack('<f', raw)), 'bad skill or dose')
    cells = [raw[t:t+28] for t in range(0, len(raw), 28)]
    sent = []
    for t, cmd in enumerate(cells):
        if START <= t < START+lost:
            cmd = bytes(8)+cmd[8:]
        elif patch and 146 <= t < 154:
            cmd = cells[129+t-146][:8]+cmd[8:]
        sent.append(cmd)
    delta = [i for i, (a,b) in enumerate(zip(cells,sent,strict=True)) if a != b]
    need(delta == list(range(START, START+lost))+(list(range(146,154)) if patch else []), 'ineffective write')
    result = b''.join(sent)
    if received is not None:
        need(type(received) is bytes and received == result, 'actuator mismatch')
    return result, dict(source=sha(raw), delivered=sha(result), prefix=sha(result[:146*28]),
                        nonplanar=sha(b''.join(c[8:] for c in sent)), changed=delta)


def remaining(ns):
    """At 350 ms one slot remains. A partially delivered action has no known grade here."""
    need(type(ns) is int and 0 < ns < prior.task.WALL_NS, 'invalid elapsed time')
    return max(0, prior.LENGTH - (ns+prior.NS-1)//prior.NS)


def answer(value, positive, um):
    """The live bit alone owns the write. The sensor-only choice is a separate comparator."""
    need(type(um) is int and 0 <= um <= 28_284_272, 'invalid displacement')
    return dict(write=prior.choose(value, positive), sensor_only=um < LIMIT)
