"""Measure an entire triplet before authorizing any of its controls. Never resume a ticket."""
import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
import multiprocessing as mp
from pathlib import Path
from threading import Event

import card209 as audit
from card209 import panel, PLAN, ARMS, HERE, encode, indices, need, read, save, sha, task, triplet
import run208 as runner


def geometry(m):
    base = m.d.xpos[m.m.body(m.env.env.robots[0].robot_model.root_body).id]
    dial = m.d.xanchor[m.j]
    return dict(dial_base=(dial-base).tolist(),dial_tcp=(dial-runner.dev.tcp(m.env)[0]).tolist(),
                other_base=(m.d.xpos[m.other]-base).tolist())


def obtain(pool,root,i,arm,replay=False,gate=None):
    job,text = task(i)
    expected = {k:gate[k] for k in ('geometry','reset')} if gate else None
    return pool.submit(runner.session,root,job,text,arm,replay,expected,geometry).result()


def collect(root,k,primary,verifier,halt):
    root.mkdir()
    save(root/'assignment.json',dict(plan=PLAN,indices=indices(k)))
    starts = []
    for i in indices(k):
        need(not halt.is_set(),'another lane stopped')
        _,data,_ = obtain(primary,root,i,'screen')
        starts.append(dict(data,key=task(i)[0]['keys']['screen']))
    gate = triplet(k,starts)
    save(root/'screen.json',starts)
    print('gate',k,gate,flush=True)
    rows = []
    if gate['eligible']:
        for i,accepted in zip(indices(k),starts,strict=True):
            row = dict(index=i,reset=accepted['reset'],bddl=task(i)[0]['bddl'],arms={})
            for arm in ARMS:
                need(not halt.is_set(),'another lane stopped')
                pid,_,d = obtain(primary,root,i,arm,False,accepted)
                cpu,_,pin = obtain(verifier,root,i,arm,True,accepted)
                need(cpu!=pid and pin==sha(encode(d['motion'])),'missing independent replay')
                entry = dict(d,replay=pin)
                row['arms'][arm] = entry
                save(root/d['key']/'checked.json',entry)
                print('replayed',i,arm,pin,flush=True)
            panel.audit.check_job(task(i)[0],row)
            save(root/f'row{i}.json',row)
            rows.append(row)
    doc = dict(plan=PLAN,screen=starts,rows=rows)
    checks = audit.group(k,doc)
    save(root/'group.json',doc)
    print('verified',k,sha(encode(doc)),[r['eligible'] for r in checks['rows']],flush=True)
    return doc


def lane(root,groups,halt):
    cfg = dict(mp_context=mp.get_context('spawn'),max_workers=1,initializer=runner.initialize,initargs=(root,))
    with ProcessPoolExecutor(**cfg) as a, ProcessPoolExecutor(**cfg) as b:
        try:
            return {k:collect(root/str(k),k,a,b,halt) for k in groups}
        except BaseException:
            halt.set()
            raise


def run(root,pin):
    need(panel.locked()[1]==PLAN and not (HERE/'card.json').exists() and not list(HERE.glob('group*.json')),
         'closed or changed plan')
    pilot = pin is None
    if pilot:
        need(not (HERE/'pilot.json').exists(),'read-only pilot')
        earlier,lanes = [],[[0]]
    else:
        earlier = [read(HERE/'pilot.json',pin)]
        need(audit.report(earlier,True)['motions']==9,'pilot was not technically complete')
        lanes = [[1,4,7],[2,5],[3,6]]
    root.mkdir(parents=True)
    save(root/'batches.json',dict(plan=PLAN,pilot=pin,lanes=lanes))
    halt = Event()
    with ThreadPoolExecutor(max_workers=len(lanes)) as publisher:
        pending = [publisher.submit(lane,root,keys,halt) for keys in lanes]
        parts = {k:d for pending_lane in pending for k,d in pending_lane.result().items()}
    doc = audit.report(earlier+[parts[k] for k in sorted(parts)],pilot)
    save(root/'verified.json',doc)
    audit.display(doc)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    phase = ap.add_mutually_exclusive_group(required=True)
    phase.add_argument('--pilot',action='store_true')
    phase.add_argument('--pin')
    args = ap.parse_args()
    run(args.root.resolve(),args.pin)
