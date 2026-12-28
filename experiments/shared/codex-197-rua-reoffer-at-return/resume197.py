"""Only three unissued slots remain in partition 4. Never reissue or reclassify the failed audit."""
import argparse
import gzip
import json
from pathlib import Path

import run197 as run
from run197 import p, host, encode, need, read, save, sha, ticket

PREFIX = '3d5bed803cd31dd3bc1446905ecc5275bb316a5d13aab0be983690de28c5a8ab'
EXCLUDED = 'b143d699ed94bd435a68cfdf4e0fda658bebb55b4f69eea091b27bea15632e0f'
FRESH = (85,86,87)


def interrupted():
    raw = gzip.decompress((p.HERE/'interrupted4.json.gz').read_bytes())
    ds = json.loads(raw)
    need(encode(ds)+b'\n'==raw and sha(encode(ds))==PREFIX and len(ds)==9 and
         p.slots(4)[len(ds):]==list(FRESH),'changed interruption point')
    for i,d in zip(p.slots(4)[:9],ds,strict=True):
        if i!=84:
            p.check(i,d)
            continue
        job,m = p.anchor(i)
        need(d['ticket']==ticket(i) and d['exclusive_at_end'] is False and job['branch']=='hold' and
             d['rgb']==m['rgb'] and d['prefix']==m['prefix'] and sha(encode(d))==EXCLUDED and
             sha(encode(d['physical']))==d['replay'] and d['wire']['commands']==d['physical']['commands_sha256'],
             'not the quarantined receipt')
        host.verify(d['wire'],'hold',m['prefix']['commands'])
    return ds


def authorize(old):
    ds = interrupted()
    session = old/'session-4'
    need(not (session/'complete.json').exists() and not (session/'receipts.json').exists() and
         read(session/'assigned.json')==dict(roster=p.locked()[1],slots=p.slots(4)) and
         sha(encode(read(session/'synthetic.json')))==p.molmo.PROFILE,'interrupted registration drift')
    for i,d in zip(p.slots(4)[:len(ds)],ds,strict=True):
        tag = ticket(i)
        src = old/tag['key']
        need(read(src/'attempt.json')==tag and read(src/'replay.lock')==tag['key'] and
             read(src/'replay.json')==dict(key=tag['key'],digest=d['replay']) and
             encode(read(src/'receipt.json'))==encode(d),'prior execution drift')
    need(all(not (old/ticket(i)['key']).exists() for i in FRESH),'pending or previously issued slot')
    return FRESH


def execute(args):
    root = args.run.resolve()
    sources = {k:getattr(args,k).resolve(strict=True) for k in ('tbd','molmo','previous','tail','original')}
    need(all(not root.is_relative_to(d) and not d.is_relative_to(root) for d in sources.values()),'overlapping paths')
    need(run.sealed_pilot(sources['previous'],sources['tail'])==run.PILOT,'different pilot')
    ids = authorize(sources['original'])
    root.mkdir()
    session = root/'session-4'
    session.mkdir()
    need(run.configure(session)==run.prior()['stack'] and run.verify_assets()==124,'stack or asset drift')
    histories = {j:run.images.tape(sources[run.task(j)[2]['source']],j) for j in sorted({i//2 for i in ids})}
    save(session/'assigned.json',dict(roster=p.locked()[1],slots=list(ids),interrupted=PREFIX))
    with run.base.sim.exclusive_device(args.gpu) as egl, \
         run.base.sim.policy_worker(run.gate.ENTRY,args.worker_python,args.dependencies) as client:
        profile = run.gate.profile(client,args.gpu)
        save(session/'synthetic.json',profile)
        need(sha(encode(profile))==p.molmo.PROFILE,'response mismatch')
        for i in ids:
            run.run_one(root,i,client,args.gpu,egl,histories[i//2])
    docs = [run.inspect(root,i) for i in ids]
    save(session/'receipts.json',docs)
    pin = sha(encode(docs))
    save(session/'complete.json',pin)
    print('SEALED',4,len(ids),pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ('run','tbd','molmo','worker-python','previous','tail','original'):
        ap.add_argument('--'+k,required=True,type=Path)
    ap.add_argument('--gpu',required=True,type=int)
    ap.add_argument('--dependencies',required=True)
    execute(ap.parse_args())
