"""Verify the unexpired portion of a planar hand-back. No simulation or actuation.

Both continuous action streams have the same absolute indices. Never shift an
expired command to a later slot. Tick indices are zero based, end is exclusive.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

PERIOD = 50_000_000
WIDTH = 28  # seven little-endian float32 commands


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return sha256(data).hexdigest()


def elapsed_ticks(ns):
    need(type(ns) is int and ns >= 0, 'expected nonnegative integer nanoseconds')
    return (ns + PERIOD - 1) // PERIOD


def deliver(fallback, proposal, wait_ns, *, handoff=146, end=154, received=None):
    """Admit only a nontrivial planar edit at every tick of [handoff, end)."""
    lag = elapsed_ticks(wait_ns)
    need(type(fallback) is type(proposal) is bytes and len(fallback) == len(proposal) and
         len(fallback) % WIDTH == 0 and type(handoff) is type(end) is int and
         0 <= handoff < end <= len(fallback)//WIDTH, 'bad shape or authority')
    need(all(abs(x) <= 1 for raw in (fallback, proposal) for x, in struct.iter_unpack('<f', raw)),
         'unbounded command')
    for tick, i in enumerate(range(0, len(fallback), WIDTH)):
        a, b = fallback[i:i+WIDTH], proposal[i:i+WIDTH]
        if handoff <= tick < end:
            need(a[8:] == b[8:] and struct.unpack('<ff', a[:8]) != struct.unpack('<ff', b[:8]),
                 'ineffective planar proposal or protected channel changed')
        else:
            need(a == b, 'proposal outside authority')
    first = min(handoff + lag, end)
    data = fallback[:first*WIDTH] + proposal[first*WIDTH:]
    if received is not None:
        need(type(received) is bytes and data == received, 'delivery differs from scheduled bytes')
    return data, dict(fallback=sha(fallback), proposal=sha(proposal), delivered=sha(data),
                      lag=lag, first=first if first < end else None, remaining=end-first,
                      changed=list(range(first, end)), prefix=sha(data[:handoff*WIDTH]),
                      nonplanar=sha(b''.join(data[i+8:i+WIDTH] for i in range(0, len(data), WIDTH))),
                      receipt_checked=received is not None)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('fallback', type=Path)
    p.add_argument('proposal', type=Path)
    p.add_argument('--wait-ns', type=int, required=True)
    p.add_argument('--handoff', type=int, default=146)
    p.add_argument('--end', type=int, default=154)
    p.add_argument('--received', type=Path)
    a = p.parse_args()
    _, proof = deliver(a.fallback.read_bytes(), a.proposal.read_bytes(), a.wait_ns, handoff=a.handoff, end=a.end,
                       received=None if a.received is None else a.received.read_bytes())
    print(json.dumps(proof, sort_keys=True))
