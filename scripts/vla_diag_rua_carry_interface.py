"""Audit two independent information losses on a bounded portion of a continuous skill.

Input is local, unpadded, little-endian float32 [time,7]. Nothing is executed.
For a real adapter use --received with an independent actuator-side capture.
"""
import argparse
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import struct

MODES = ('native','q255','mean','mean_q255')
ROW = struct.Struct('<7f')
PAIR = struct.Struct('<2f')


def require(cond,why):
    if not cond:
        raise ValueError(why)


def sha(b):
    return sha256(b).hexdigest()


def convert(source, mode, *, first, stop, width, received=None):
    """Take complete blocks only. Quantize after, not before, mean compression."""
    require(type(source) is bytes and len(source)%ROW.size == 0, 'expected packed [T,7]')
    n = len(source)//ROW.size
    require(mode in MODES and all(type(u) is int for u in (first,stop,width)) and
            0 <= first < stop <= n and width > 0 and (stop-first)%width == 0, 'need a whole number of blocks')
    data = list(ROW.iter_unpack(source))
    require(all(abs(x) <= 1 for row in data for x in row), 'invalid normalized command')
    output = bytearray(source)
    for a in range(first,stop,width):
        block = data[a:a+width]
        if mode in ('mean','mean_q255'):
            avg = [fsum(v[j] for v in block)/width for j in (0,1)]
            block = [PAIR.unpack(PAIR.pack(*avg))]*width
        for i,v in enumerate(block,a):
            xy = v[:2]
            if mode in ('q255','mean_q255'):
                xy = [round(x*127)/127 for x in xy]
            PAIR.pack_into(output,i*ROW.size,*xy)
    actual = bytes(output)
    if received is not None:
        require(type(received) is bytes and actual == received, 'receiver does not match the declared interface')
    diff = []
    for t in range(n):
        pos = t*ROW.size
        if actual[pos:pos+28] != source[pos:pos+28]:
            require(first <= t < stop and actual[pos+8:pos+28] == source[pos+8:pos+28], 'forbidden edit')
            diff.append(t)
    after = list(ROW.iter_unpack(actual))
    delta = [[a[j]-b[j] for a,b in zip(after,data,strict=True)] for j in (0,1)]
    maximum = max(abs(x) for d in delta for x in d)
    integrated = max(abs(fsum(d[k:k+width])) for k in range(first,stop,width) for d in delta)
    proof = dict(source=sha(source), delivered=sha(actual), ticks=n, width=width, first=first, stop=stop,
                 unmodified=sha(source[:first*28]+source[stop*28:]+b''.join(source[i+8:i+28]
                                for i in range(first*28,stop*28,28))), first_change=diff[0] if diff else None,
                 changed_rows=len(diff), max_abs_error=maximum, max_abs_block_sum_error=integrated,
                 mode=mode, receipt_verified=received is not None)
    return actual,proof


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    cli.add_argument('--mode',choices=MODES,default='native')
    for name in ('first','stop','width'):
        cli.add_argument('--'+name,type=int,required=True)
    cli.add_argument('--received',type=Path)
    a = cli.parse_args()
    try:
        _,report = convert(a.source.read_bytes(),a.mode,first=a.first,stop=a.stop,width=a.width,
                           received=None if a.received is None else a.received.read_bytes())
    except (ValueError,OSError) as exc:
        cli.error(str(exc))
    print(json.dumps(report,sort_keys=True,allow_nan=False))
