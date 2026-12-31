"""Single-view proposal protocol. No simulator, scene ids, permissions or evaluator data."""
import math
from pathlib import Path
import struct
import sys
from time import perf_counter_ns as now

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-369-rua-alignment-authority')]
import policy369 as prev
from policy369 import enc, need, sha

WIDTH = 16*prev.SPAN
SIZE = 16+2*WIDTH


def packet(text,rgb,x):
    need(type(x) is int and abs(x)<3000000,'invalid public reading')
    return struct.pack('<i',x)+prev.packet(text,rgb)


def receive(stream):
    sensor = stream.read(4)
    if not sensor:
        return None
    need(len(sensor)==4,'partial sensor')
    body = stream.readline(513)+stream.read(prev.SIZE)
    target,text,rgb = prev.parse(body)
    x, = struct.unpack('<i',sensor)
    data = packet(text,rgb,x)
    need(data==sensor+body,'framing drift')
    return data,x,target,text,rgb


def select(blob,x):
    need(type(blob) is bytes and len(blob)==SIZE and type(x) is int and abs(x)<3000000,'bad calibrated input')
    a,b = struct.unpack_from('<2d',blob)
    need(a!=b and all(math.isfinite(k) and abs(k)<3000000 for k in (a,b)),'invalid centres')
    branch = int(abs(x-b)<abs(x-a))
    start = 16+branch*WIDTH
    return branch,blob[start:start+WIDTH]


def reply(data,x,bank,start,**response):
    branch,heads = select(bank,x)
    need(struct.pack('<i',x)==data[:4],'mismatched sensor')
    row = prev.reply(data[4:],bank=heads,ns=now()-start,**response)
    row.update(packet=sha(data),branch=branch)
    return row


def skill(directory):
    import numpy as np
    bank = (directory/'motor.bin').read_bytes()
    templates = np.frombuffer((directory/'visual.bin').read_bytes(),dtype='<f8').reshape(2,4,4,-1)
    need(templates.shape[-1]==64*64*3,'wrong prototype shape')
    print(enc(dict(motor=sha(bank),visual=sha(templates.tobytes()))).decode(),flush=True)
    while inputs := receive(sys.stdin.buffer):
        data,x,target,_,rgb = inputs
        start = now()
        branch,_ = select(bank,x)
        logits = prev.distances(rgb,templates[branch,target])
        row = reply(data,x,bank,start,logits=logits)
        print(enc(row).decode(),flush=True)


if __name__=='__main__':
    skill(Path(sys.argv[1]))
