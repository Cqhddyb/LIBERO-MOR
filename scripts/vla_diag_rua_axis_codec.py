"""Offline paired OSC transport checks. No policies, step commands or task scores."""
from __future__ import annotations

import numpy as np

if __package__:
    from . import vla_diag_rua_command_codec as codec
else:
    import vla_diag_rua_command_codec as codec

AXES = {'xyz':slice(0,3),'rot':slice(3,6)}
SCALES = {'q127':127,'q7':7}
CUT = 120
TICKS = 280


def check(tape):
    if (not isinstance(tape,np.ndarray) or tape.shape!=(TICKS,7) or tape.dtype!=np.dtype('<f4') or
            not np.isfinite(tape).all() or np.max(np.abs(tape))>1):
        raise ValueError('expected a finite normalized [280,7] float32 log')


def transform(tape,axis,mode):
    """Use the existing integer transport, then copy only the registered channel group."""
    check(tape)
    if axis not in AXES or mode not in SCALES:
        raise ValueError('expected xyz/rot and q127/q7')
    x = tape.copy()
    k = AXES[axis]
    x[CUT:,k] = codec.transport(tape[CUT:],mode)[:,k]
    return x


def verify(tape,received,axis,mode):
    """Scalar round-to-even; require exact bytes even on untouched channels and signed zeros."""
    check(tape)
    check(received)
    if axis not in AXES or mode not in SCALES:
        raise ValueError('unknown condition')
    scale = SCALES[mode]
    begin = 0 if axis=='xyz' else 3
    expected = tape.copy()
    for t in range(CUT,TICKS):
        for j in range(begin,begin+3):
            expected[t,j] = round(float(tape[t,j])*scale)/scale
    if expected.tobytes()!=received.tobytes():
        raise ValueError('wrong bytes in the decoded or applied commands')
    diff = np.abs(received.astype(np.float64)-tape)
    bits = received.view('<u4')!=tape.view('<u4')
    ticks = np.flatnonzero((diff>0).any(axis=1))
    wire = np.flatnonzero(bits.any(axis=1))
    return dict(changed_ticks=len(ticks),changed_values=int(np.count_nonzero(diff)),max_abs=float(diff.max()),
                squared=float(np.square(diff).sum()),first=int(ticks[0]+1) if ticks.size else None,
                first_wire=int(wire[0]+1) if wire.size else None,signed_zero=int(np.count_nonzero(bits & (diff==0))))
