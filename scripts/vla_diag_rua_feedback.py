"""Count paired reference/frozen/feedback outcomes without a simulator or a policy."""
from __future__ import annotations

from collections.abc import Mapping

ARMS = ('reference', 'frozen', 'feedback')


def paired(roster, outcomes):
    """One binary event on three matched paths. True means the event was observed.

    Supply the independently frozen IDs, not a list inferred from the responses.
    Loss/recovery terms are intended for desired events such as strict success.
    This function does not authenticate trials or infer causal mechanisms.
    """
    ids = tuple(roster)
    if (not ids or not all(type(k) is str and k.strip() for k in ids)
            or len(set(ids)) != len(ids) or not isinstance(outcomes, Mapping)
            or set(ids) != set(outcomes)):
        raise ValueError('one complete result per distinct registered request required')
    patterns = {format(i, '03b'): 0 for i in range(8)}
    counts = dict.fromkeys(ARMS, 0)
    for k in ids:
        row = outcomes[k]
        if (not isinstance(row, Mapping) or set(row) != set(ARMS)
                or any(type(row[arm]) is not bool for arm in ARMS)):
            raise ValueError('three observed booleans required; missing is not a failure')
        patterns[''.join('1' if row[arm] else '0' for arm in ARMS)] += 1
        for arm in ARMS:
            counts[arm] += int(row[arm])
    lost = patterns['100'] + patterns['101']
    return dict(n=len(ids), counts=counts, patterns=patterns,
                lost_when_frozen=lost, restored=patterns['101'], still_lost=patterns['100'],
                restoration_rate=patterns['101'] / lost if lost else None,
                lost_only_with_feedback=patterns['110'], gained_only_with_feedback=patterns['001'],
                feedback_vs_frozen=dict(gained=patterns['001'] + patterns['101'],
                                        lost=patterns['010'] + patterns['110']))


def compare_wires(reference, frozen, feedback_request, feedback_wire, mode):
    """Check a 7D OSC transport pair. Compare numbers, not zero sign bits, for first changes."""
    import numpy as np
    if __package__:
        from .vla_diag_rua_command_codec import residual
    else:
        from vla_diag_rua_command_codec import residual
    if mode not in ('q127', 'q7'):
        raise ValueError('use the same finite precision channel for both branches')
    streams = reference, frozen, feedback_request, feedback_wire
    if any(not isinstance(v, np.ndarray) or v.dtype != np.float32 or v.ndim != 2
           or v.shape != reference.shape or not v.size or v.shape[1] != 7 for v in streams):
        raise ValueError('expected equal nonempty float32 [ticks, 7] streams')
    err = residual(reference, frozen, mode)
    residual(feedback_request, feedback_wire, mode)
    if any(v[:, 6].tobytes() != reference[:, 6].tobytes() for v in streams[1:]):
        raise ValueError('gripper schedule changed')

    def first(a, b):
        ticks = np.flatnonzero(np.any(a != b, axis=1))
        return int(ticks[0] + 1) if len(ticks) else None

    u, w = first(reference, feedback_request), first(frozen, feedback_wire)
    if u is not None and (err['first'] is None or u <= err['first']):
        raise ValueError('changed request before a transport error could affect feedback')
    if w is not None and (u is None or w < u):
        raise ValueError('changed transport before the request changed')
    return dict(residual=err, first_servo=u, first_wire=w)
