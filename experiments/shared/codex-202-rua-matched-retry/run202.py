"""Only new controller continuations. Admit the first paired start on both policies before other starts."""
import argparse
import gc
from pathlib import Path

import numpy as np

import plan202 as panel
from plan202 import CHUNKS, NAMES, PROFILES, encode, need, p, read, save, sha, slots, ticket
import run199 as tbd
import run201 as base
from run201 import runner


def replay(root,i):
    job,m = panel.anchor(i)
    tag = ticket(i)
    t,h,_ = p.task(job['index'])
    runner.replay_motion(root/tag['key'],tag,job,m,t,h,chunk=CHUNKS[job['controller']])


def inspect(root,i):
    return runner.inspect(root,i,panel=panel)


def session(root,arm,s):
    need(arm in NAMES and type(s) is int and -1<=s<panel.SHARDS,'unknown controller or shard')
    return root/f'{arm}-session-{s}'


def sealed(root,arm):
    folder = session(root,arm,-1)
    ids = slots(arm,-1)
    docs = [inspect(root,i) for i in ids]
    need(len(docs)==2 and read(folder/'assigned.json')==dict(arm=arm,slots=ids,roster=panel.locked()[1]) and
         sha(encode(read(folder/'synthetic.json')))==PROFILES[arm] and
         read(folder/'complete.json')==sha(encode(docs)) and
         encode(read(folder/'receipts.json'))==encode(docs),'unverified first controller pair')
    return docs


def authorize(root,arm,s,pilot):
    path = session(root,arm,s)
    need(not path.exists(),'session already reserved')
    ids = slots(arm,s)
    need(ids and len(ids)%2==0 and all(panel.anchor(i)[0]['controller']==arm for i in ids),'incomplete assignment')
    if s==-1:
        need(pilot is None and not (panel.HERE/'pilot.json').exists(),'sealed pilot is read-only')
    else:
        both = {k:sealed(root,k) for k in NAMES}
        need(pilot and sha(encode(both))==pilot and encode(read(panel.HERE/'pilot.json'))==encode(both),
             'both controllers must pass the same first start')
    need(all(not (root/ticket(i)['key']).exists() for i in ids),'existing or unresolved continuation')
    return ids


def profile(arm,client,gpu):
    need(arm in NAMES,'unknown profile')
    record = tbd.profile(client,gpu) if arm=='a' else runner.gate.profile(client,gpu)
    need(sha(encode(record))==PROFILES[arm] and runner.exclusive(client,gpu),'unexpected policy or device')
    return record


def issue(root,i,arm,client,gpu,egl,history):
    job,m = panel.anchor(i)
    tag = ticket(i)
    need(job['controller']==arm and job['reuse'] is None and runner.exclusive(client,gpu) and
         p.host.digest(history)==m['prefix']['commands'],'unregistered, reused, or busy')
    t,h,_ = p.task(job['index'])
    path = root/tag['key']
    path.mkdir()
    save(path/'attempt.json',tag)
    env = runner.admission.handover(t,path,egl,h)
    try:
        tape,raw = runner.control(env,t,client,history,job,m,chunk=CHUNKS[arm])
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as f:
        np.save(f,tape,allow_pickle=False)
    save(path/'primary.json',raw)
    base.audit_child(__file__,root,i)
    raw.pop('private')
    raw.update(ticket=tag,replay=sha(encode(raw['physical'])),exclusive_at_end=runner.exclusive(client,gpu))
    save(path/'receipt.json',raw)
    inspect(root,i)
    print('VERIFIED',i,arm,raw['replay'],flush=True)


def run(args):
    root = args.run.resolve()
    sources = {k:getattr(args,k).resolve(strict=True) for k in p.POLICIES}
    need(all(not root.is_relative_to(d) and not d.is_relative_to(root) for d in sources.values()),'overlap')
    arm,s = args.arm,args.shard
    ids = authorize(root,arm,s,args.pilot)
    root.mkdir(exist_ok=True)
    work = session(root,arm,s)
    work.mkdir()
    need(runner.configure(work)==runner.prior()['stack'] and runner.verify_assets()==124,'stack or assets changed')
    tapes = {i:base.history(sources[p.anchor(i//2)['source']],i//2) for i in ids}
    save(work/'assigned.json',dict(arm=arm,roster=panel.locked()[1],slots=ids))
    entry = tbd.gate.NATIVE.entry if arm=='a' else runner.gate.ENTRY
    with runner.base.sim.exclusive_device(args.gpu) as egl, \
         runner.base.sim.policy_worker(entry,args.worker_python,args.dependencies) as client:
        save(work/'synthetic.json',profile(arm,client,args.gpu))
        for i in ids:
            issue(root,i,arm,client,args.gpu,egl,tapes[i])
    docs = [inspect(root,i) for i in ids]
    save(work/'receipts.json',docs)
    pin = sha(encode(docs))
    save(work/'complete.json',pin)
    print('VERIFIED SHARD',arm,s,len(ids),pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    for name in (*p.POLICIES,'worker-python'):
        ap.add_argument('--'+name,type=Path)
    ap.add_argument('--slot',type=int)
    ap.add_argument('--arm',choices=NAMES)
    ap.add_argument('--shard',choices=range(-1,panel.SHARDS),type=int)
    ap.add_argument('--pilot')
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--dependencies')
    args = ap.parse_args()
    if args.replay:
        replay(args.replay.resolve(strict=True),args.slot)
    else:
        run(args)
