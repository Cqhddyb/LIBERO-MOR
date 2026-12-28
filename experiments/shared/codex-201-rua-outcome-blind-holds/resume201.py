"""Continue only *unissued pairs* after a recorded device rejection. Never reopen the original session."""
import argparse
import gzip
import json
from pathlib import Path

import run201 as run
from run201 import panel as p, need, read, encode, sha, save, ticket, host, images

PILOT = '3ccfa7fd51beec931995a0621afb2261e5546102c16bd9f457125bc5ef5d1f73'
# shard -> (last attempted return, exact prefix of receipts). No inferred retries.
STOPS = {1:(4,'dc5d1361660a820635fc969dd1ef35ffa3673c615bdeb621a7c1cebbd3e83844')}


def part(path):
    raw = gzip.decompress(path.read_bytes())
    docs = json.loads(raw)
    need(type(docs) is list and encode(docs)+b'\n'==raw,'noncanonical evidence')
    return docs


def cut(s):
    need(type(s) is int and s in STOPS,'unregistered interruption')
    i,pin = STOPS[s]
    ids = p.slots(s)
    docs = part(p.HERE/f'interrupted{s}.json.gz')
    need(sha(encode(docs))==pin and docs and ids[len(docs)-1]==i,'different interruption')
    for j,d in zip(ids[:len(docs)],docs,strict=True):
        if j!=i:
            p.check(j,d)
            continue
        # Verify evidence without changing the failed flag or invoking an accepting scorer.
        m = p.anchor(j)
        need(d['exclusive_at_end'] is False and d['ticket']==ticket(j) and d['prefix']==m['prefix'] and
             len(d['rgb'])==len(set(d['rgb']))==2 and all(host.base.valid(k) for k in d['rgb']+[d['first_input']]),
             'missing rejected record')
        if d['ticket']['mode']=='hold':
            need(sha(encode(d['physical']))==d['replay'] and d['wire']['commands']==d['physical']['commands_sha256'],
                 'unbound motion')
            host.verify(d['wire'],'hold',m['prefix']['commands'])
        else:
            need(d['prior_motion']==p.old.existing()[m['prior_hold']]['replay'],'changed sensor-only record')
    fresh = [j for j in ids[len(docs):] if j//2!=i//2]
    need(len(fresh)%2==0 and all(j^1 in fresh for j in fresh),'incomplete pair')
    return docs,fresh


def verify_prior(root,i,d):
    tag = ticket(i)
    folder = root/tag['key']
    need(read(folder/'attempt.json')==tag and encode(read(folder/'receipt.json'))==encode(d),'changed past attempt')
    images.images((folder/'pair.rgb').read_bytes(),d)
    if tag['mode']=='hold':
        need(read(folder/'replay.lock')==tag['key'] and
             read(folder/'replay.json')==dict(key=tag['key'],digest=d['replay']),'missing prior replay')
    else:
        need(not any((folder/k).exists() for k in ('primary.json','actions.npy','replay.lock','replay.json')),
             'unexpected motion')


def authorize(root,s):
    docs,fresh = cut(s)
    start = [run.inspect(root,i) for i in p.slots(-1)]
    pilot = root/'session--1'
    need(sha(encode(start))==read(pilot/'complete.json')==PILOT and
         encode(read(pilot/'receipts.json'))==encode(start)==encode(read(p.HERE/'pilot.json')),'pilot drift')
    session = root/f'session-{s}'
    ids = p.slots(s)
    need(p.locked()[1]==run.PLAN and read(session/'assigned.json')==dict(roster=run.PLAN,slots=ids) and
         not any((session/f).exists() for f in ('complete.json','receipts.json')) and
         not (root/f'tail-{s}').exists(),'unbound or finished session')
    for i,d in zip(ids[:len(docs)],docs,strict=True):
        verify_prior(root,i,d)
    need(all(not (root/ticket(i)['key']).exists() for i in ids[len(docs):]),'attempted or unresolved ticket')
    return fresh


def execute(args):
    root = args.run.resolve(strict=True)
    sources = {k:getattr(args,k).resolve(strict=True) for k in p.POLICIES}
    need(all(not root.is_relative_to(d) and not d.is_relative_to(root) for d in sources.values()),'overlapping inputs')
    s = args.shard
    ids = authorize(root,s)
    need(ids,'nothing to issue')
    # Same ticket namespace as the original trial. A second attempt cannot obtain a new directory.
    session = root/f'tail-{s}'
    session.mkdir()
    need(run.configure(session)==run.prior()['stack'] and run.verify_assets()==124,'asset or stack drift')
    tapes = {i:run.history(sources[p.anchor(i)['source']],i) for i in ids}
    save(session/'assigned.json',dict(roster=run.PLAN,slots=ids,interrupted=STOPS[s][1]))
    with run.runner.base.sim.exclusive_device(args.gpu) as egl:
        for i in ids:
            run.issue(root,i,tapes[i],args.gpu,egl)
    docs = [run.inspect(root,i) for i in ids]
    save(session/'receipts.json',docs)
    pin = sha(encode(docs))
    save(session/'complete.json',pin)
    print('VERIFIED TAIL',s,len(ids),pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ('run',*p.POLICIES):
        ap.add_argument('--'+k,type=Path,required=True)
    ap.add_argument('--gpu',type=int,required=True)
    ap.add_argument('--shard',choices=list(STOPS),type=int,required=True)
    execute(ap.parse_args())
