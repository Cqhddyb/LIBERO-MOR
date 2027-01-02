"""Static transverse pad controls, independent raw collision lookup and read-only audit."""
from __future__ import annotations
import argparse
from importlib.metadata import version
from itertools import product
from pathlib import Path
import random
import re
import sys
from time import monotonic, sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
import audit_controls487 as audit
from audit_controls487 import c
from long487 import HERE, ROOT, read, digest, encode, check, WHITE, YELLOW, A, B, OVEN, PLATES

BASE = dict(pilot='e3ed746751655b783c18187b43c0b0e4d4a3bfc3be7e9bc8d8ee95defd0d9f2c',
            remaining='1e54b5dc1713a4fe6b23d150bf0ebd02aa4663eb59454b5b9ce895dc4cd9f601')
CUPS = (WHITE,YELLOW)
GAPS = (-500,50000)  # um, outside face of intended pad
ORDER = list(product(CUPS,(1,2),GAPS))
SCHEMA = 'core-mug-static-pad-v1'


def references():
    starts = {}
    for phase,key in BASE.items():
        doc = read(HERE/(phase+'.json'))
        check(digest(encode(doc))==key, 'endpoint receipts changed')
        audit.audit(doc,phase)
        for r in doc['rows']:
            starts[r['task'],r['slot']] = r['handover']
    check(len(starts)==len(set(starts.values()))==10, 'start drift')
    return starts


def pin():
    return digest(encode(dict(schema=SCHEMA, starts=list(references().items()), placements=ORDER, base=BASE,
                              code=digest(Path(__file__).read_bytes().replace(b'\r\n',b'\n')))))


def ticket(store,task,i):
    return store/('pad487-'+digest(encode([SCHEMA,task,i])))


def raw_index(m):
    # Do not use the monitor's ownership map, finger list or contact flags.
    ids = {}
    for gid in range(m.ngeom):
        match = re.search(r'finger([12])(_pad)?_collision$', m.geom(gid).name or '')
        if match:
            key = int(match[1]), bool(match[2])
            check(key not in ids, 'multiple grippers')
            ids[key] = gid
    check(set(ids) == set(product((1,2),(True,False))), 'finger layout')
    return ids


def outside_delta(pad, other, axes, half, vertices, gap_um):
    import numpy as np
    vec = pad-other
    length = np.linalg.norm(vec)
    check(.02<length<.12 and gap_um in GAPS, 'invalid open pads or gap')
    outward = vec/length
    projected = np.abs(axes.T@outward)
    check(abs(projected.max()-1)<1e-8, 'not a pad normal')
    depth = projected @ half
    tip = vertices[np.argmin(vertices @ outward)]
    return pad + (depth + gap_um*1e-6)*outward - tip


def raw_counts(d, m, ids):
    links = []
    for event in d.contact:
        for a,b in [(event.geom1,event.geom2),(event.geom2,event.geom1)]:
            if a in ids.values():
                links.append((int(a),int(m.geom_bodyid[b])))
    # Order per mug: left body, left pad, right body, right pad.
    return [[links.count((ids[key],m.body(name+'_main').id)) for key in sorted(ids)] for name in CUPS]


def observe(env, judge, mug, side, gap, targets):
    import numpy as np
    import mujoco
    m,d = env.sim.model._model,env.sim.data._data
    clock = d.time
    ids = raw_index(m)
    pad, other = ids[side,True],ids[3-side,True]
    check(m.geom_type[pad]==mujoco.mjtGeom.mjGEOM_BOX, 'non-box pad')
    gids,_,_ = c.collision_boxes(m,d,mug)
    signs = np.array(list(product((-1.,1.),repeat=3)))
    points = np.vstack([(signs*m.geom_size[k]) @ d.geom_xmat[k].reshape(3,3).T + d.geom_xpos[k] for k in gids])
    delta = outside_delta(d.geom_xpos[pad], d.geom_xpos[other], d.geom_xmat[pad].reshape(3,3),
                          m.geom_size[pad], points, gap)
    c.translate(m,d,mug,delta)
    env.sim.forward()
    judge.check_sim_healthy(env)
    raw = raw_counts(d,m,ids)
    measured = judge.FourSuiteFingerMonitor(env, ordered_candidates=targets).observe(1)[0]
    check(d.time==clock, 'static test advanced')
    return dict(mug=mug, side=side, gap_um=gap, raw=raw, monitor=[measured.get(k,0) for k in CUPS],
                advanced=False, state=judge.state_sha256(env.get_sim_state()))


def decode_record(r):
    check(set(r)=={'mug','side','gap_um','raw','monitor','advanced','state'} and r['advanced'] is False and
          re.fullmatch('[a-f0-9]{64}',r['state']) and type(r['side']) is type(r['gap_um']) is int and
          (r['mug'],r['side'],r['gap_um']) in ORDER and len(r['raw'])==len(r['monitor'])==2 and
          all(len(v)==4 and all(type(n) is int and 0<=n<10000 for n in v) for v in r['raw']) and
          all(type(n) is int and n in range(4) for n in r['monitor']), 'invalid static record')
    masks = [int(bool(a+b)) + 2*int(bool(d+e)) for a,b,d,e in r['raw']]
    idx = CUPS.index(r['mug'])
    side = r['side']
    return dict(pad=r['raw'][idx][2*side-1]>0, intended=bool(masks[idx]&side),
                opposite=bool(masks[idx]&(3-side)), other=masks[1-idx]!=0,
                indicated=bool(r['monitor'][idx]&side), wrong_side=bool(r['monitor'][idx]&(3-side)),
                indicated_other=bool(r['monitor'][1-idx]), agreement=masks==r['monitor'])


def report(doc):
    starts = references()
    check(set(doc)=={'schema','grant','rows'} and doc['schema']==SCHEMA and doc['grant']==pin() and
          [(r['task'],r['slot']) for r in doc['rows']]==list(starts), 'wrong schedule')
    groups = {name:[] for name in ('overlap','gap')}
    for row in doc['rows']:
        check(set(row)=={'task','slot','handover','observations'} and type(row['slot']) is int and
              row['handover']==starts[row['task'],row['slot']] and
              [(r['mug'],r['side'],r['gap_um']) for r in row['observations']]==ORDER and
              len({r['state'] for r in row['observations']})==8,'receipt mismatch')
        for r in row['observations']:
            groups['gap' if r['gap_um']>0 else 'overlap'].append(decode_record(r))
    def total(rows):
        return dict(n=len(rows),**{k:sum(x[k] for x in rows) for k in rows[0]},
                    detected=sum(x['intended'] and x['indicated'] for x in rows),
                    false_indications=sum(not x['intended'] and x['indicated'] for x in rows))
    return {k:total(rows) for k,rows in groups.items()}


def execute(store,grant):
    check(sys.platform=='win32' and sys.version.split()[0]=='3.10.22' and sys.flags.isolated and
          sys.flags.dont_write_bytecode and Path.cwd().resolve()==ROOT and
          all(version(k)==v for k,v in c.STACK.items()) and pin()==grant,'runtime or grant mismatch')
    starts, root = references(), store/'judge487-pads'
    check(not root.exists() and not any(ticket(store,*k).exists() for k in starts),'already issued')
    eps = c.h.audit486.raw_inputs()[0]
    sources = {t:c.h.source(t,eps) for t in (OVEN,PLATES)}
    ready, cut = 0, monotonic()+300
    while ready<3:
        check(monotonic()<cut, 'admission timeout')
        ready = ready+1 if c.capacity(store,root,11) else 0
        if ready<3:
            sleep(3)
    root.mkdir()
    c.save(root/'grant.json', [grant,list(starts.items()),ORDER])
    judge = c.initialize(root)
    import numpy as np
    results = []
    for (task,i),base in starts.items():
        check(pin()==grant and c.capacity(store,root,8.8),'source drift or capacity')
        path,rows,init = sources[task]
        x,y = rows[A,i],rows[B,i]
        c.save(ticket(store,task,i),[grant,task,i,base])
        print('issued',task,i,flush=True)
        random.seed(x['seed'])
        np.random.seed(x['seed'])
        env = judge.make_deterministic_env(path,use_camera=False)
        try:
            _, state = judge.reset_and_handover(env,np.asarray(init[i]),seed=x['seed'],goal_predicates=x['goal_predicates'])
            check(state==base,'different physical handover')
            saved = env.get_sim_state().copy()
            record = dict(task=task,slot=i,handover=state,observations=[])
            for mug,side,gap in ORDER:
                check(c.capacity(store,root),'stopped or low memory')
                env.set_state(saved.copy())
                env.sim.forward()
                check(judge.state_sha256(env.get_sim_state())==base,'restore changed')
                record['observations'].append(observe(env,judge,mug,side,gap,y['primary_targets']))
            c.save(root/f'{task}_{i}.json',record)
            results.append(record)
        finally:
            env.close()
        print('closed',task,i,flush=True)
    data = dict(schema=SCHEMA,grant=grant,rows=results)
    report(data)
    c.save(root/'complete.json',data)
    print('complete',digest(encode(data)))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store',type=Path)
    parser.add_argument('--issue')
    parser.add_argument('--pin',action='store_true')
    args = parser.parse_args()
    if args.issue or args.store:
        check(args.store and args.issue and not args.pin,'missing registration')
        execute(args.store.resolve(strict=True),args.issue)
    elif args.pin:
        print(pin())
    else:
        data = read(HERE/'pads.json')
        print(report(data),digest(encode(data)))
