"""Reuse only the 123 transport and worker. All 72 model inputs here are new."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from panel126 import HERE, base, encode, need, old, packet, panel, sha

PANEL = 'f10c705d3cbafca66cfd6fb51d6b6264ecae18ae5a73fc6b974583942fc83b2c'


def locked():
    spec = panel()
    need(sha(encode(spec)+b'\n')==PANEL, 'unregistered inputs')
    return spec


def identity():
    return sha(encode(dict(panel=PANEL,policy=base.PINS['8b'],worker=base.model.code())))


def verify(spec,doc,n):
    rows, gates = doc['records'], doc['gates']
    need(n in (4,72) and set(doc)=={'records','gates'} and len(rows)==n and
         set(gates)=={r['gate'] for r in rows},'wrong count or session')
    for key,gate in gates.items():
        base.gate('8b',gate)
        need(key==sha(encode(gate)), 'unbound worker')
    pin = identity()
    for j,r in zip(spec['jobs'][:n],rows,strict=True):
        need(set(r)=={'gate','reply','spec'} and r['spec']==pin, 'wrong deployment')
        old.verify(j,r['reply'])
    return sha(encode(rows[:4]))


def run(packets,out,cmd,stop,pilot):
    spec = locked()
    if stop==72:
        need(pilot==verify(spec,base.load(out,4),4),'pilot must be bound')
    else:
        need(stop==4 and not pilot and not out.exists(),'new pilot directory required')
    old.run_panel(spec,identity(),lambda g:base.gate('8b',g),(spec['states'],packets),out,cmd,stop,packet_fn=packet)
    doc = base.load(out,stop)
    print(stop,verify(spec,doc,stop),sha(encode(doc)+b'\n'))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('packets',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--command',required=True,type=json.loads)
    p.add_argument('--stop',choices=(4,72),type=int,required=True)
    p.add_argument('--pilot')
    a = p.parse_args()
    run(a.packets,a.out,a.command,a.stop,a.pilot)
