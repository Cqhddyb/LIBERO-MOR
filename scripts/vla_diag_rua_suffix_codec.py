"""Isolate an action codec after a common block boundary. No live policy or device calls."""
from __future__ import annotations

from hashlib import sha256
import json
import numpy as np

import vla_diag_rua_command_codec as codec

HORIZON = 280
BOUNDARY = 120
LEVELS = {'q127':127, 'q7':7}


def need(x, message):
    if not x:
        raise ValueError(message)


def sha(blob):
    return sha256(blob).hexdigest()


def pin(data):
    return sha(json.dumps(data, sort_keys=True, separators=(',',':'), allow_nan=False).encode('ascii'))


def validate(tape):
    need(isinstance(tape,np.ndarray) and tape.dtype == np.dtype('<f4') and tape.shape == (HORIZON,7)
         and np.isfinite(tape).all() and np.max(np.abs(tape)) <= 1, 'expected 280 normalized seven-channel commands')


def transform(tape, mode):
    validate(tape)
    need(mode in LEVELS, 'not a registered quantizer')
    out = tape.copy()
    out[BOUNDARY:] = codec.transport(tape[BOUNDARY:],mode)
    return out


def verify(tape, applied, mode):
    """Independent scalar round-to-even. The integer link has no negative zero."""
    validate(tape)
    validate(applied)
    need(mode in LEVELS, 'unknown channel')
    need(applied[:BOUNDARY].tobytes() == tape[:BOUNDARY].tobytes() and
         applied[:,6].tobytes() == tape[:,6].tobytes(), 'pre-handoff command or gripper changed')
    scale = LEVELS[mode]
    values = [[round(float(x)*scale)/scale for x in row[:6]] for row in tape[BOUNDARY:]]
    need(np.asarray(values,dtype='<f4').tobytes() == applied[BOUNDARY:,:6].tobytes(), 'wrong transport bytes')
    report = codec.residual(tape[BOUNDARY:],applied[BOUNDARY:],mode)
    if report['first'] is not None:
        report['first'] += BOUNDARY
    byte_diff = (tape.view('<u4') != applied.view('<u4'))
    changes = np.flatnonzero(byte_diff.any(axis=1))
    return dict(report, first_wire=int(changes[0]+1) if len(changes) else None,
                signed_zero=int(np.count_nonzero(byte_diff & (tape == applied))))


def proof(tape, states, slot, source):
    validate(tape)
    need(len(states) == HORIZON and source in ('tbd','molmo') and type(slot) is int, 'source proof')
    out = dict(slot=slot,source=source,original=sha(tape.tobytes()),prefix=sha(tape[:BOUNDARY].tobytes()),
               gripper=sha(tape[:,6].tobytes()),states=pin(states[:BOUNDARY]))
    for mode in LEVELS:
        sent = transform(tape,mode)
        verify(tape,sent,mode)
        out[mode] = sha(sent.tobytes())
    return out


def divergence(original, changed, first):
    """A byte change is not a movement. Never assign a missing difference a zero time."""
    need(len(original) == len(changed) == HORIZON and (first is None or type(first) is int and
         BOUNDARY < first <= HORIZON), 'missing state horizon or invalid onset')
    different = [i for i,(x,y) in enumerate(zip(original,changed,strict=True),1) if x != y]
    start = different[0] if different else None
    need(start is None or first is not None and start >= first, 'state changed before numeric command')
    return dict(first_state=start, different_states=len(different), different_end=original[-1] != changed[-1])
