"""Apply the locked AT02e control to low workspaces. This program never runs a policy."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
import multiprocessing
import os
from pathlib import Path
import sys
import traceback

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-187-atlas-low-workspaces'))
import audit187 as source
from audit187 import g, encode, need, read, save, sha
from bank_audit import HERE as OLD, bank
import dual_census as census
from dual_census import w
from native_reset import configure, engine, observe, passed
from reset_census import prior

VERSION = 'atlas-low-robot-witness-v1'
DEV = ('akita_black_bowl','porcelain_mug')
LOCK = {**census.LOCK,
    '../../../scripts/vla_diag_atlas_metrics.py':'b97e190e1f02f02e42bbd01c46bf283e0cae2bf0e4d21edaab111de86bb966d0',
    '../../../scripts/vla_diag_atlas_rua.py':'d13b38b5a50047c9af84294b678bdca55e12961d1ecf2b578a01826da121b8f8',
    '../codex-022/bridge_v2.py':'d2e086947c738ed78956647f3da7bff51d95515a3d0a73d53b7167020d841040'}


def signature(s):
    """Entity-only rubric required by the frozen TransferRecorder. Not a BDDL source or trial ID."""
    room = {'basket':'main','wooden_tray':'kitchen'}[s.receiver]
    sig = bank.SCENES['--'.join((room,s.a,s.b))]
    need(s.id in g.low.SCENES and s.objects==sig.objects and s.id!=sig.id and
         all(s.detail(k)==sig.detail(k) and s.assignments(k)==sig.assignments(k) for k in bank.ASSIGNMENTS),
         'incompatible scoring vocabulary')
    return sig


def schedule():
    for name,pin in LOCK.items():
        need(sha((OLD/name).read_bytes().replace(b'\r\n',b'\n'))==pin,'control changed: '+name)
    old = set()
    for filename,pin in (('witnesses.json',census.PREVIOUS),
                         ('dual_census.json','5a1bf3071f87526e8577cb62b24947092b072e68dbfc058afce6bd0a79ec47d5')):
        data = read(OLD/filename)
        need(sha(encode(data)+b'\n')==pin,'prior control receipts')
        old.update(d['key'] for d in data['rows'])
    cpu,egl = source.evidence()
    ids = egl['passed']
    early = [i for i in ids if (g.scene(i).a,g.scene(i).b)==DEV]
    need(len(early)==4 and len(ids)==90 and w.STEPS==560,'unexpected admission')
    jobs = []
    for k in early+[i for i in ids if i not in early]:
        s = g.scene(k)
        sig = signature(s)
        for n,goal in enumerate(w.BRANCHES):
            st = cpu['rows'][k]['branches'][n]['state']
            meta,_ = s.compile(0,goal)
            key = sha(encode([w.RULE,w.pc.VERSION,meta['request_id'],st['trace'],st['end'],w.STEPS]))
            jobs.append(dict(key=key,slot=k,scene=s.id,start=meta['start_id'],goal=goal,request=meta['request_id'],
                             bddl=meta['bddl_sha256'],semantic=meta['semantic_id'],seed=meta['seed'],
                             vocabulary=sha(encode([sig.objects,sig.detail(goal)])),trace=st['trace'],end=st['end']))
    keys = {j['key'] for j in jobs}
    need(len(old)==360 and len(keys)==len(jobs)==180 and keys.isdisjoint(old) and
         len({j['start'] for j in jobs})==90 and len({j['request'] for j in jobs})==180,'duplicate control')
    return dict(schema=VERSION,cpu=source.CPU,egl=source.EGL,controller=sha(encode(LOCK)),jobs=jobs)


@lru_cache(None)
def locked():
    d = read(HERE/'plan.json')
    need(encode(d)==encode(schedule()),'changed roster')
    return d['jobs'],sha(encode(d))


def job(i):
    need(type(i) is int and 0<=i<180,'unregistered control')
    return locked()[0][i]


def ticket(i):
    return dict(index=i,key=job(i)['key'],roster=locked()[1])


def inspect(i,row):
    j = job(i)
    need(set(row)=={'ticket','physical','replay'} and encode(row['ticket'])==encode(ticket(i)) and
         row['replay']==sha(encode(row['physical'])),'receipt, replay or roster drift')
    return w.score(j['goal'],row['physical'])


def handover(j,folder,existing):
    s = g.scene(j['slot'])
    need(s.id==j['scene'] and j['goal'] in w.BRANCHES,'wrong workspace')
    path,seed = g.admission.task_file(s,0,j['goal'],folder,existing=existing)
    need(seed==j['seed'] and sha(path.read_bytes())==j['bddl'],'low BDDL mismatch')
    env = engine(path,seed)
    try:
        state = observe(env,s,seed)
        need(passed(state) and state['trace']==j['trace'] and state['end']==j['end'] and
             abs(float(env.env.workspace_offset[2])-g.WORLD[s.arena][2])<1e-6,'handover mismatch')
        return env
    except BaseException:
        env.close()
        raise


def execute(payload):
    root,i,replay = payload
    j = job(i)
    folder = root/j['key']
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    if replay:
        need(read(folder/'ticket.json')==ticket(i),'different parent')
        save(folder/'replay.lock',ticket(i))
    else:
        folder.mkdir()
        save(folder/'ticket.json',ticket(i))
    env = None
    try:
        env = handover(j,folder,replay)
        tape = np.load(folder/'actions.npy',allow_pickle=False) if replay else None
        # The physical engine, contact bodies and coordinates all belong to the new workspace.
        result,u = w.episode(env,signature(g.scene(j['slot'])),j['goal'],tape)
        w.score(j['goal'],result)
        if not replay:
            with (folder/'actions.npy').open('xb') as stream:
                np.save(stream,u,allow_pickle=False)
            save(folder/'primary.json',result)
            return j['key']
        need(tape.dtype==np.float32 and u.tobytes()==tape.tobytes() and
             encode(result)==encode(read(folder/'primary.json')),'physical trace mismatch')
        row = dict(ticket=ticket(i),physical=result,replay=sha(encode(result)))
        inspect(i,row)
        save(folder/'receipt.json',row)
        return row
    except BaseException:
        (folder/'error.txt').write_text(traceback.format_exc(),encoding='utf8')
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def run(root,workers,pilot_pin):
    pilot = pilot_pin is None
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 1<=workers<=12,'CPU gate')
    if pilot:
        root.mkdir()
    else:
        prev = read(root/'pilot.json')
        need(len(prev)==8 and sha(encode(prev))==pilot_pin,'wrong pilot')
        for i,row in enumerate(prev):
            inspect(i,row)
            need(read(root/job(i)['key']/'receipt.json')==row,'individual pilot drift')
    session = root/('first' if pilot else 'remaining')
    session.mkdir()
    need(configure(session)==prior()['stack'] and g.p.verify_assets()==read(g.HERE/'plan.json')['assets'],'runtime drift')
    w.geo.jaw.verify_robot()
    ids = list(range(8) if pilot else range(8,180))
    need(not any((root/job(i)['key']).exists() for i in ids),'unresolved attempt')
    save(session/'roster.json',[ticket(i) for i in ids])
    for replay in (False,True):
        results = []
        # Never replay in the process that generated the actions.
        with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
            for i,r in zip(ids,pool.map(execute,[(root,i,replay) for i in ids]),strict=True):
                results.append(r)
                print('REPLAY' if replay else 'PRIMARY',i,flush=True)
        if not replay:
            need(results==[job(i)['key'] for i in ids],'wrong control order')
    for i,row in zip(ids,results,strict=True):
        inspect(i,row)
    save(root/('pilot.json' if pilot else 'rest.json'),results)
    print('SEALED',len(results),sha(encode(results)),flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--root',type=Path)
    ap.add_argument('--workers',type=int,default=4)
    ap.add_argument('--pilot-pin')
    a = ap.parse_args()
    if a.freeze:
        save(HERE/'plan.json',schedule())
    print('plan',locked()[1])
    if a.root:
        run(a.root.resolve(),a.workers,a.pilot_pin)
