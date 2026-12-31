"""A single missing proprioceptive channel crossed with a partial OSC write.

Pure byte-level reference. No simulator or policy state. Inputs are one fresh
7-channel little-endian float32 proposal per logical step. Do not use this as a
joint-torque intervention or feed the applied command back as a new proposal.
"""
import struct

MODES = ('calibrated', 'missing_x', 'attenuated', 'combined')
START, END, TICKS = 90, 190, 280


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def observe(mode, eef_x_um):
    require(mode in MODES and type(eef_x_um) is int and abs(eef_x_um) < 3000000, 'invalid public sensor')
    return None if mode in ('missing_x', 'combined') else eef_x_um


def apply(mode, tick, proposal):
    require(mode in MODES and type(tick) is int and 0 <= tick < TICKS, 'invalid control tick or mode')
    require(type(proposal) is bytes and len(proposal) == 28 and
            all(-1 <= v <= 1 for v in struct.unpack('<7f', proposal)), 'invalid native command')
    if mode in ('attenuated', 'combined') and START <= tick < END:
        return struct.pack('<f', 0.5 * struct.unpack_from('<f', proposal)[0]) + proposal[4:]
    return proposal


def check(mode, proposed, applied):
    require(mode in MODES and all(type(v) is bytes and len(v) == 28*TICKS for v in (proposed, applied)),
            'missing physical writes')
    changed = []
    for tick in range(TICKS):
        a = proposed[tick*28:tick*28+28]
        b = applied[tick*28:tick*28+28]
        require(apply(mode, tick, a) == b, 'unregistered change at tick '+str(tick))
        if a != b:
            changed.append(tick)
    return changed
