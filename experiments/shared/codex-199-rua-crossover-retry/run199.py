"""Online TBD-VLA forks at measured returns. Inspect existing tickets, never resend them."""
import argparse
from pathlib import Path

import plan199 as panel
from plan199 import CHUNK, PROFILE, encode, images, need, read, save, sha, slots, task, ticket
import run197 as runner
from resume110 import exclusive, policy_profile

gate = runner.base.gate


def inspect(root,i):
    return runner.inspect(root,i,panel=panel)


def authorize(root,shard,pilot):
    ids = slots(shard)
    if shard==-1:
        need(pilot is None and not root.exists(),'pilot already reserved')
    else:
        session = root/'session--1'
        rows = [inspect(root,j) for j in slots(-1)]
        need(pilot and sha(encode(rows))==pilot==read(session/'complete.json') and
             encode(rows)==encode(read(session/'receipts.json')) and sha(encode(read(session/'synthetic.json')))==PROFILE,
             'incomplete or different pilot')
    need(all(not (root/ticket(j)['key']).exists() for j in ids),'attempted or pending slot')
    return ids


def profile(client,gpu):
    gate.handshake(client.info,gate.NATIVE.entry.read_bytes(),gate.NATIVE)
    client.smoke_check()
    need(exclusive(client,gpu),'shared during warmup')
    doc = policy_profile(client)
    need(exclusive(client,gpu) and sha(encode(doc))==PROFILE,'changed synthetic response or shared GPU')
    return doc


def run(args):
    root = args.run.resolve()
    sources = {name:getattr(args,name).resolve(strict=True) for name in images.p.PINS}
    need(all(not root.is_relative_to(d) and not d.is_relative_to(root) for d in sources.values()),'history overlap')
    ids = authorize(root,args.shard,args.pilot)
    root.mkdir(exist_ok=args.shard!=-1)
    session = root/f'session-{args.shard}'
    session.mkdir()
    need(runner.configure(session)==runner.prior()['stack'] and runner.verify_assets()==124,'asset or stack drift')
    histories = {i:images.tape(sources[task(i)[2]['source']],i) for i in ids}
    save(session/'assigned.json',dict(roster=panel.locked()[1],slots=ids))
    with runner.base.sim.exclusive_device(args.gpu) as egl, \
         runner.base.sim.policy_worker(gate.NATIVE.entry,args.worker_python,args.dependencies) as client:
        save(session/'synthetic.json',profile(client,args.gpu))
        for i in ids:
            runner.issue(root,i,client,args.gpu,egl,histories[i],panel=panel,chunk=CHUNK,runner=__file__)
    docs = [inspect(root,i) for i in ids]
    save(session/'receipts.json',docs)
    pin = sha(encode(docs))
    save(session/'complete.json',pin)
    print('VERIFIED SHARD',args.shard,len(ids),pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    for name in ('tbd','molmo','worker-python'):
        ap.add_argument('--'+name,type=Path)
    ap.add_argument('--slot',type=int)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--shard',type=int,choices=range(-1,panel.SHARDS))
    ap.add_argument('--dependencies')
    ap.add_argument('--pilot')
    args = ap.parse_args()
    if args.replay:
        runner.replay(args.replay.resolve(),args.slot,panel=panel,chunk=CHUNK)
    else:
        run(args)
