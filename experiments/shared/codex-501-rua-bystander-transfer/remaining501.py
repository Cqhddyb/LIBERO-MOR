"""No retry. First replay only for positions 1-5. Never enter position 6. First issues only for 7-64.

This cannot create an original pilot/rest seal. The only output is a separate
partial audit with an irrevocably missing physical endpoint at position six.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic,sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
import frontier501 as front
from frontier501 import bank, HERE, ROOT, canonical, digest, live, need, read, save, source, v

ORIGINAL = 'a57b8d11f81b0197db28ff41a24f0e70d51e85b6a2c2cfaf5cb5b65f3bf70916'


def lanes(p):
    # Only one renderer at a time; retire before the third environment.
    status = front.partition(p)
    steps = [('verify',list(range(5)))]
    for a in range(6,64,8):
        rows = list(range(a,min(a+8,64)))
        steps.extend(('write',rows[b:b+2]) for b in range(0,len(rows),2))
        steps.append(('verify',rows))
    ids = []
    for how,indices in steps:
        need(len(indices)<=(2 if how=='write' else 8),'worker span')
        for i in indices:
            need(status[i]==('unused' if how=='write' else 'replay'),'forbidden issue')
            status[i] = 'replay' if how=='write' else 'verified'
            ids.append(bank.keyset(p['jobs'][i])[0 if how=='write' else 2])
    need(len(set(ids))==len(ids)==121 and status.count('verified')==63 and status[5]=='unknown','incomplete suffix')
    return [dict(action=k,positions=ids) for k,ids in steps]


def sources():
    return bank.sources()|{k.relative_to(ROOT).as_posix():source(k) for k in (Path(__file__),HERE/'frontier501.py')}


def ticket(p):
    need(digest(read(HERE/'interruption.json'))==ORIGINAL,'changed frontier')
    return dict(name='incomplete-physical-audit-only',original=ORIGINAL,lanes=lanes(p),sources=sources())


def preflight(p,data,roots,t):
    name = 'partial-'+digest(t)
    root = roots[0]/name
    v.guard(roots[0],root)
    need(not any(os.path.lexists(r/k) for r in roots for k in ('STOP',name)) and
         not any(os.path.lexists(HERE/('partial'+ext)) for ext in ('.json.gz','.seal.json')) and
         digest(front.verify(p,data,roots))==ORIGINAL,'wrong frontier')
    return root


def quiescent(roots,root,is_write):
    # No control window or live worker exists while waiting. Never pause an active episode.
    until = monotonic()+420
    while monotonic()<until:
        v.guard(roots[0],root)
        need(not any(os.path.lexists(r/'STOP') for r in roots),'manual stop')
        if v.capacity()>(10.25 if is_write else 9.7):
            return
        sleep(3)
    raise ValueError('insufficient idle capacity')


def run(p,data,roots,t):
    import vla_diag_pair_runtime as rt
    store = roots[0]
    root = preflight(p,data,roots,t)
    v.ready(roots,root)
    need(bank.locked()[0]==p and ticket(p)==t and preflight(p,data,roots,t)==root,'changed admission')
    rt.reserve(store,root.name)
    save(root/'issued.spent',t)
    train = live.material(data,roots)
    frontier = read(HERE/'interruption.json')['slots']
    for z,lane in enumerate(t['lanes']):
        write = lane['action']=='write'
        quiescent(roots,root,write)
        group = rt.reserve(root,'serial-'+str(z))
        save(group/'lane.json',lane)
        with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                                 initargs=(group,rt.sim.locked())) as worker:
            for i in lane['positions']:
                j = p['jobs'][i]
                v.guard(store,root)
                need(i!=5 and sources()==t['sources'] and not any(os.path.lexists(r/'STOP') for r in roots), 'stop or drift')
                key,reset,again = bank.keyset(j)
                folder = store/key
                if write:
                    need(i>=6 and frontier[i]['state']=='unused' and v.capacity()>9.2,'no first issue')
                    front.owners(roots,j,'unused')
                    rt.reserve(store,key)
                    save(folder/'issued.spent',j)
                    save(rt.reserve(store,reset)/'owner',key)
                    token = None
                else:
                    stamp,first = front.inspect(data,roots,train,j,'replay')
                    need(i>=6 or stamp==frontier[i]['primary'],'wrong prefix')
                    save(rt.reserve(store,again)/'owner',key)
                    m = first['motion']
                    token = dict(commands=m['commands'],motion=digest(m))
                    save(folder/'replay.spent',token)
                print('issued',lane['action'],i+1,flush=True)
                pid,out = worker.submit(rt.once,p['host'],live.execute,root,j,token).result(timeout=210)
                if write:
                    save(folder/'primary.pid',pid)
                    raw = (folder/'front.bin').read_bytes()
                    need(v.sha(raw)==j['front'],'view drift')
                    out['cross'] = live.products(train,raw)
                    save(folder/'primary.json',out)
                    front.inspect(data,roots,train,j,'replay')
                else:
                    need(pid!=read(folder/'primary.pid'),'shared process')
                    save(folder/'replay.pid',pid)
                    save(folder/'verified.json',dict(first,**out))
                    front.inspect(data,roots,train,j,'verified')
                print('returned',i+1,flush=True)
        save(group/'closed',digest(lane))
    doc = collect(p,data,roots,t)
    save(root/'closed',digest(doc))
    print('sealed partial only',digest(doc))


def collect(p,data,roots,t):
    import numpy as np
    store = roots[0]
    root = store/('partial-'+digest(t))
    front.interrupted(p,roots)
    need(read(root/'issued.spent')==t and ticket(p)==t,'different scope')
    for z,lane in enumerate(t['lanes']):
        group = root/('serial-'+str(z))
        need(read(group/'lane.json')==lane and read(group/'closed')==digest(lane),'incomplete segment')
    train = live.material(data,roots)
    matrix = np.frombuffer(train,np.uint8).reshape(32,-1)
    need([[int((r.astype(np.int64)*s).sum()) for s in matrix] for r in matrix]==data[1]['gram'],'training dot mismatch')
    frozen = read(HERE/'interruption.json')['slots']
    units = []
    for i,j in enumerate(p['jobs']):
        stage = 'unknown' if i==5 else 'verified'
        stamp,part = front.inspect(data,roots,train,j,stage)
        need(i>=6 or stamp==frozen[i]['primary'],'changed prefix')
        x = np.frombuffer((store/j['key']/'front.bin').read_bytes(),np.uint8).astype(np.int64)
        need([int((r*x).sum()) for r in matrix]==part['cross'],'bad cross product')
        units.append(part)
    return dict(permit=digest(t),grid=front.GRID,complete_score=None,units=units)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('prepare','preflight','issue','publish'))
    cli.add_argument('--roots',required=True,type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    roots = v.inventory(args.roots)
    p,data = bank.locked()
    t = ticket(p)
    path = HERE/'partial.release.json'
    if args.action!='publish':
        preflight(p,data,roots,t)
    if args.action=='prepare':
        save(path,t)
    else:
        need(args.pin==digest(t) and read(path)==t,'wrong partial authorization')
        if args.action=='issue':
            run(p,data,roots,t)
        elif args.action=='publish':
            doc = collect(p,data,roots,t)
            need(read(roots[0]/('partial-'+digest(t))/'closed')==digest(doc),'not closed')
            buf = (canonical(doc)+'\n').encode('ascii')
            need(not any(s in buf for s in (b'\\',b'@',b'/data/',b'D:/',b'GPU-')),'private data')
            v.skill.put(HERE/'partial.json.gz',gzip.compress(buf,mtime=0))
            save(HERE/'partial.seal.json',dict(evidence=digest(doc),grid=front.GRID,permit=digest(t)))
            print('partial evidence',digest(doc))
    print(args.action,digest(t))
