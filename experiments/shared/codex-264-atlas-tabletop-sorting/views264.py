"""Paired two-view gate. Run only on a registered, idle, exclusive renderer."""
import argparse
from functools import lru_cache
import gzip
import json
import os
from pathlib import Path

import gate264 as cpu
from gate264 import HERE, PLAN, encode, g, need, p, read, save, sha
from gate224 import exclusive, verify_device

PARENT = '101c0ab00208ca424c3028fe64d3ee13fac18f642d91b94e1f52d852fae86103'
PILOT = '3bfbc038529eadbc324284c0fd2aaba2b729ee0ba8eb31fd58a06498e2db45d0'
DEVICE = ['NVIDIA GeForce RTX 4090','595.84']


@lru_cache(None)
def physical():
    raw = gzip.decompress((HERE/'cpu.json.gz').read_bytes())
    doc = json.loads(raw)
    first = read(HERE/'cpu_pilot.json')
    need(sha(encode(first))==PILOT and first['rows']==doc['rows'][:4] and sha(encode(doc))==PARENT and
         raw==encode(cpu.panel(doc['rows'],False))+b'\n' and len(doc['passed'])==175,'invalid physical evidence')
    return doc


def ticket(i):
    t = cpu.ticket(i,'egl')
    need(i in physical()['passed'],'excluded start')
    return dict(t,physical=sha(encode(physical()['rows'][i])))


def inspect(row):
    i = row['ticket']['slot']
    need(set(row)=={'ticket','branches'} and encode(row['ticket'])==encode(ticket(i)) and
         len(row['branches'])==2,'missing branch or wrong physical parent')
    return g.admission.camera.gpu_check(physical()['rows'][i]['branches'][0]['state'],row['branches'])


def panel(rows,pilot,hardware):
    ids = physical()['passed']
    need(type(pilot) is bool and [r['ticket']['slot'] for r in rows]==(ids[:1] if pilot else ids)
         and hardware==DEVICE,'unexpected order, subset or device')
    ok,bad = [],{}
    for row in rows:
        i = row['ticket']['slot']
        why = inspect(row)
        if why:
            bad[str(i)] = why
        else:
            ok.append(i)
    return dict(plan=PLAN,stage='egl',parent=PARENT,hardware=hardware,pilot=pilot,rows=rows,passed=ok,
                rejected=bad,**cpu.coverage(ok))


def run(root,gpu,pilot_pin=None):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and type(gpu) is int and gpu>=0,'initial device mask')
    ids = physical()['passed']
    pilot = pilot_pin is None
    root = root.resolve()
    if pilot:
        root.mkdir()
        rows,todo = [],ids[:1]
    else:
        first = read(root/'pilot.json')
        rows,todo = first['rows'],ids[1:]
        need(sha(encode(first))==pilot_pin==read(root/'pilot/complete.json') and
             encode(first)==encode(panel(rows,True,DEVICE)) and first['passed']==ids[:1],'invalid pilot')
    need(all(not (root/str(i)).exists() for i in todo),'issued start')
    session = root/('pilot' if pilot else 'remaining')
    session.mkdir()
    need(p.old.verify_assets()==p.locked()[0]['assets'] and g.configure(session)==g.prior()['stack'],'stack or assets')
    need(verify_device(gpu)==DEVICE,'different camera hardware')
    with g.admission.camera.exclusive_device(gpu) as egl:
        save(session/'assigned.json',dict(plan=PLAN,slots=todo,pilot=pilot_pin,parent=PARENT,hardware=DEVICE))
        for i in todo:
            exclusive(gpu)
            work = root/str(i)
            work.mkdir()
            t = ticket(i)
            save(work/'ticket.json',t)
            branches = g.admission.measure_gpu(cpu.scene(i),0,work,egl,goals=p.GOALS)
            exclusive(gpu)
            row = dict(ticket=t,branches=branches)
            save(work/'pair.json',row)
            print('egl',i,sha(encode(row)),inspect(row),flush=True)
            rows.append(row)
        need(verify_device(gpu)==DEVICE,'hardware drift')
    doc = panel(rows,pilot,DEVICE)
    for row in rows:
        d = root/str(row['ticket']['slot'])
        need(encode(read(d/'pair.json'))==encode(row) and encode(read(d/'ticket.json'))==encode(row['ticket']),
             'receipt mismatch')
    save(root/('pilot.json' if pilot else 'complete.json'),doc)
    pin = sha(encode(doc))
    save(session/'complete.json',pin)
    print('SEALED',pin,len(doc['passed']),len(doc['rejected']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--gpu',type=int,required=True)
    ap.add_argument('--pilot-pin')
    run(**vars(ap.parse_args()))
