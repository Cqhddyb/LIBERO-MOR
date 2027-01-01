"""Diagnose a bounded, one-decision recovery skill. No GPU or simulator imports.

Inputs to a participant are JUST the fixed prompt and three RGB frames.
Physical support comes from paired, separately executed branches. Do not use
success labels to reconstruct a missing branch or a missing answer.
"""
from hashlib import sha256
from math import sqrt
import struct

if __package__:
    from . import vla_diag_atlas_relational_carry as task
else:
    import vla_diag_atlas_relational_carry as task

VERSION = 'carry-xy-compensation-v1'
LOSSES = (2, 9)
MISSING = 129
HANDOFF = 146
LENGTH = 8
BLOCK = 28
NS = 50_000_000
need = task.need


def sha(raw):
    return sha256(raw).hexdigest()


def intervene(raw, lost, patch, *, received=None):
    """Little-endian, finite normalized float32 x 7. Preserve all nonplanar bits."""
    need(type(raw) is bytes and len(raw) == task.TICKS*BLOCK and type(lost) is int and lost in LOSSES
         and type(patch) is bool and all(abs(v) <= 1 for v, in struct.iter_unpack('<f', raw)), 'invalid treatment')
    tape = bytearray(raw)
    for t in range(MISSING, MISSING+lost):
        tape[t*BLOCK:t*BLOCK+8] = bytes(8)
    if patch:
        for t in range(LENGTH):
            to, src = (HANDOFF+t)*BLOCK, (MISSING+t)*BLOCK
            tape[to:to+8] = raw[src:src+8]
    sent = bytes(tape)
    if received is not None:
        need(type(received) is bytes and received == sent, 'actuator drift')
    delta = [t for t in range(task.TICKS) if raw[t*BLOCK:t*BLOCK+8] != sent[t*BLOCK:t*BLOCK+8]]
    need(len(delta) == lost+LENGTH*patch, 'ineffective treatment')
    return sent, dict(source=sha(raw), delivered=sha(sent), prefix=sha(sent[:HANDOFF*BLOCK]),
                      changed=delta, nonplanar=sha(b''.join(sent[t+8:t+BLOCK] for t in range(0,len(sent),BLOCK))))


def prompt(instruction, positive):
    need(type(positive) is bool and type(instruction) is str and instruction.isascii() and instruction,
         'bad prompt')
    threshold = 'at least' if positive else 'less than'
    return (f'User: {instruction}.\nThe robot has lifted the object. Images in order: front just before '
            'the horizontal move, front now, wrist now. Estimate the horizontal progress of the held '
            'object along the requested direction since the first image. Ignore the vertical lift.\n'
            f'Statement: The object has moved {threshold} 6.5 centimeters along that direction.\n'
            'Return one JSON object whose only key is "feedback" and whose boolean value is the truth '
            'value of that statement. No explanation or Markdown.')


def progress(signals, role, line):
    """Compare the two pictured instants, not the last frame to an unshown reset."""
    ax, ay, size2 = task.axis(line, role)
    need(len(signals) >= HANDOFF, 'missing handoff')
    n = role//2*4
    x, y = [signals[HANDOFF-1][k]-signals[124][k] for k in (n,n+1)]
    need(type(x) is int and type(y) is int, 'missing pose')
    dot = ax*x+ay*y
    return dict(um=round(dot/sqrt(size2)), reached=dot >= 0 and dot*dot >= 65000**2*size2)


def choose(value, positive):
    need(type(value) is type(positive) is bool, 'not a binary decision')
    return value != positive


def timely(wait_ns):
    need(type(wait_ns) is int and 0 < wait_ns < task.WALL_NS, 'unbound elapsed time')
    return (wait_ns+NS-1)//NS < LENGTH


def decision(no, yes, patch):
    """Exact potential outcomes only; no prorating correct answers by response time."""
    need(all(type(v) is bool for v in (no,yes,patch)), 'unknown decision or outcome')
    result = yes if patch else no
    return dict(no=no, yes=yes, chosen=result, possible=no or yes, informative=no != yes,
                rescue=result and not no, harm=no and not result, both=no and yes, neither=not (no or yes))
