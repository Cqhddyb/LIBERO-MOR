"""Final idle-queue frontier. No resume of any actor, renderer or issued command."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import remaining501 as prev
from frontier501 import bank, HERE, canonical, digest, live, need, read, save, source, v

FIRST = '2764f03201d3f6b9df57b86229b0d68401f847e2dc4816a9d36d8661e833038e'


def check_prior(p,roots):
    prev.front.interrupted(p,roots)
    name = 'partial-'+FIRST
    root = roots[0]/name
    permit = prev.ticket(p)
    need(digest(permit)==FIRST and read(HERE/'partial.release.json')==permit==read(root/'issued.spent') and
         [r for r in roots if os.path.lexists(r/name)]==roots[:1] and root.resolve(strict=True)==root and
         {x.name for x in root.iterdir()}=={'issued.spent',*[f'serial-{i}' for i in range(14)]} and
         not any(os.path.lexists(HERE/x) for x in ('partial.json.gz','partial.seal.json')),'different partial batch')
    for i,part in enumerate(permit['lanes'][:14]):
        d = root/f'serial-{i}'
        need(d.resolve(strict=True)==d and read(d/'lane.json')==part and
             (read(d/'closed')==digest(part) if i<13 else not os.path.lexists(d/'closed')),'unexpected lane')
    need(permit['lanes'][13]==dict(action='write',positions=[26,27]),'not at first-issue guard')


def order(p):
    prev.front.partition(p)
    status = ['verified']*5+['unknown']+['verified']*16+['replay']*5+['unused']*37
    return status


def census(p,data,roots):
    check_prior(p,roots)
    train = live.material(data,roots)
    frozen = read(HERE/'interruption.json')['slots']
    slots = []
    for i,(j,st) in enumerate(zip(p['jobs'],order(p),strict=True)):
        stamp,u = prev.front.inspect(data,roots,train,j,st)
        need(i>=6 or stamp==frozen[i]['primary'],'changed initial observation')
        slots.append(dict(ids=bank.keyset(j),state=st,primary=stamp,row=digest(u) if u is not None else None))
    return dict(earlier=FIRST,grid=digest(p),slots=slots,complete_score=None)


def lanes(p):
    state = order(p)
    lanes = [dict(action='verify',positions=list(range(22,27)))]
    for i in range(27,64,6):
        ix = list(range(i,min(i+6,64)))
        lanes.extend(dict(action='write',positions=[j]) for j in ix)
        lanes.append(dict(action='verify',positions=ix))
    for lane in lanes:
        write = lane['action']=='write'
        for i in lane['positions']:
            need(state[i]==('unused' if write else 'replay'),'duplicate, uncertain or reordered')
            state[i]='replay' if write else 'verified'
    need(state.count('verified')==63 and state[5]=='unknown','invalid suffix')
    return lanes


def permit(p,cut):
    return dict(frontier=digest(cut),original=FIRST,grid=digest(p),schedule=lanes(p),
                code=source(Path(__file__)),score=None)


def before(p,data,roots,t):
    name = 'suffix-'+digest(t)
    root = roots[0]/name
    v.guard(roots[0],root)
    need(not any(os.path.lexists(r/k) for r in roots for k in ('STOP',name)) and
         digest(census(p,data,roots))==t['frontier'] and not any(os.path.lexists(HERE/x) for x in
         ('attrition.json.gz','attrition.seal.json')), 'changed frontier or issued')
    return root


def run(p,data,roots,t,cut):
    import vla_diag_pair_runtime as rt
    root = before(p,data,roots,t)
    store = roots[0]
    v.ready(roots,root)
    need(before(p,data,roots,t)==root and bank.locked()[0]==p and permit(p,cut)==t,'changed sources')
    rt.reserve(store,root.name)
    save(root/'issued.spent',t)
    train = live.material(data,roots)
    for z,lane in enumerate(t['schedule']):
        write = lane['action']=='write'
        prev.quiescent(roots,root,write)
        group = rt.reserve(root,'job-'+str(z))
        save(group/'lane.json',lane)
        with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                                 initargs=(group,rt.sim.locked())) as worker:
            for i in lane['positions']:
                j = p['jobs'][i]
                v.guard(store,root)
                need(i>=22 and prev.sources()==read(HERE/'partial.release.json')['sources'] and
                     source(Path(__file__))==t['code'] and not any(os.path.lexists(r/'STOP') for r in roots),'stop or drift')
                key,reset,again = bank.keyset(j)
                folder = store/key
                if write:
                    need(i>=27 and cut['slots'][i]['state']=='unused' and v.capacity()>9.2,'no first issue')
                    prev.front.owners(roots,j,'unused')
                    rt.reserve(store,key)
                    save(folder/'issued.spent',j)
                    save(rt.reserve(store,reset)/'owner',key)
                    token = None
                else:
                    stamp,first = prev.front.inspect(data,roots,train,j,'replay')
                    need(i>=27 or stamp==cut['slots'][i]['primary'],'wrong primary')
                    save(rt.reserve(store,again)/'owner',key)
                    token = dict(commands=first['motion']['commands'],motion=digest(first['motion']))
                    save(folder/'replay.spent',token)
                print('issued',lane['action'],i+1,flush=True)
                pid,out = worker.submit(rt.once,p['host'],live.execute,root,j,token).result(timeout=210)
                if write:
                    save(folder/'primary.pid',pid)
                    raw = (folder/'front.bin').read_bytes()
                    need(v.sha(raw)==j['front'],'front changed')
                    out['cross'] = live.products(train,raw)
                    save(folder/'primary.json',out)
                else:
                    need(pid!=read(folder/'primary.pid'),'same replay process')
                    save(folder/'replay.pid',pid)
                    save(folder/'verified.json',dict(first,**out))
                prev.front.inspect(data,roots,train,j,'replay' if write else 'verified')
                print('returned',i+1,flush=True)
        save(group/'closed',digest(lane))
    doc = collect(p,data,roots,t,cut)
    save(root/'closed',digest(doc))
    print('closed partial audit only',digest(doc))


def collect(p,data,roots,t,cut):
    import numpy as np
    root = roots[0]/('suffix-'+digest(t))
    check_prior(p,roots)
    need(read(root/'issued.spent')==t==permit(p,cut) and digest(cut)==t['frontier'],'wrong suffix')
    for z,lane in enumerate(t['schedule']):
        group = root/('job-'+str(z))
        need(read(group/'lane.json')==lane and read(group/'closed')==digest(lane),'incomplete worker')
    train = live.material(data,roots)
    mat = np.frombuffer(train,np.uint8).reshape(32,-1)
    need([[int((r.astype(np.int64)*s).sum()) for s in mat] for r in mat]==data[1]['gram'],'wrong Gram matrix')
    out = []
    for j,x in zip(p['jobs'],cut['slots'],strict=True):
        state = 'unknown' if x['state']=='unknown' else 'verified'
        stamp,u = prev.front.inspect(data,roots,train,j,state)
        need((x['state']=='unused' or stamp==x['primary']) and
             (x['state'] not in ('unknown','verified') or digest(u)==x['row']), 'prior receipt drift')
        raw = (roots[0]/j['key']/'front.bin').read_bytes()
        y = np.frombuffer(raw,np.uint8).astype(np.int64)
        need([int((y*r).sum()) for r in mat]==u['cross'],'bad cross term')
        out.append(u)
    return dict(grid=digest(p),pilot=prev.front.PILOT,earlier=FIRST,actual=digest(t),frontier=digest(cut),
                complete_score=None,units=out)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('prepare','preflight','issue','publish'))
    cli.add_argument('--roots',type=Path,required=True)
    cli.add_argument('--pin')
    args = cli.parse_args()
    roots = v.inventory(args.roots)
    p,data = bank.locked()
    if args.action=='prepare':
        cut = census(p,data,roots)
        t = permit(p,cut)
        before(p,data,roots,t)
        save(HERE/'frontier.json',cut)
        save(HERE/'suffix.release.json',t)
    else:
        cut = read(HERE/'frontier.json')
        t = permit(p,cut)
        need(read(HERE/'suffix.release.json')==t and digest(t)==args.pin,'unrecognized suffix')
        if args.action=='preflight':
            before(p,data,roots,t)
        if args.action=='issue':
            run(p,data,roots,t,cut)
        elif args.action=='publish':
            doc = collect(p,data,roots,t,cut)
            need(read(roots[0]/('suffix-'+digest(t))/'closed')==digest(doc),'not closed')
            buf = (canonical(doc)+'\n').encode('ascii')
            need(not any(s in buf for s in (b'\\',b'@',b'/data/',b'D:/',b'GPU-')),'private data')
            v.skill.put(HERE/'attrition.json.gz',gzip.compress(buf,mtime=0))
            save(HERE/'attrition.seal.json',dict(evidence=digest(doc),actual=digest(t),complete_score=None))
            print('attrition only',digest(doc))
    print(args.action,'frontier',digest(cut),'suffix',digest(t))
