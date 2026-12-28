"""Two interrupted shards. Preserve issued receipts; dispatch only untouched slots."""
from __future__ import annotations

import argparse
from pathlib import Path

import run188 as run
from run188 import base, check, configure, encode, gate, inspect, need, p, prior, read, save, sha, verify_assets

PILOT = '2b3d6c9490495f73fd0d860ec026335d3727e72e875dedf6b82a6ebf0e428bea'
PRIOR = {3:{16:'9da9e7fe4b76730616c3069003d0c9d128f7951626bcc781e97364d8ead706ec',
         17:'30edc32b200848d1962fcc03d3916f365dc6f4d748a5faebaf123efc71162b04',
         18:'8a99c41e46bb8ecd99667328024ca9e7422768d2c601d3d1a0cd03c6dfbf0708'},
         7:{32:'18418cdf1cd7bc30fc1db427e46032c26a063d085f8fd79f013d6d746ffa9e46',
             33:'73a908effde3860c167c13dfcb808c6ca48f7011183b5bccd5714185a856cc8f',
             34:'9228a6f124977d45d614fa36bf1a1984c35c16760d583257b34934ded85003e7',
             35:'69914490ab31e40a228ec6110d516caebee5beaa0b05a47699686796e2e68f75',
             64:'8131be7ad93666ef5c4442fa205853523ed118cee1ed2199af7bf62fa68c3ce9'}}
GROUPS = {4:3,12:3,20:3,28:3,16:7,24:7}
EXCLUDED = {18:3,64:7}


def remaining(group):
    need(type(group) is int and group in GROUPS,'unregistered resume group')
    s = GROUPS[group]
    return [i for i in p.slots(s) if i//4==group and i not in PRIOR[s]]


def quarantined(d):
    i = d['ticket']['slot']
    need(i in EXCLUDED and d['ticket']==p.ticket(i) and d['exclusive_at_end'] is False and
         sha(encode(d))==PRIOR[EXCLUDED[i]][i] and d['replay']==sha(encode(d['physical'])),
         'unknown technical exclusion')
    # This is not an eligibility check. It must *fail* the original validator.
    try:
        check(i,d)
    except ValueError as exc:
        need(str(exc)=='wrong trial or device','unexpected error')
    else:
        raise ValueError('nonexclusive result accepted')


def previous(root,s):
    pilot = [inspect(root,i) for i in p.slots(-1)]
    first = root/f'session-{s}'
    need(sha(encode(pilot))==PILOT and run.matched(0,pilot) and not (first/'complete.json').exists() and
         read(first/'assigned.json')==dict(roster=p.locked()[1],slots=p.slots(s)) and
         sha(encode(read(first/'synthetic.json')))==p.ref.PROFILE,'invalid pilot or session')
    data = []
    for i,pin in PRIOR[s].items():
        tag = p.ticket(i)
        folder = root/tag['key']
        if i in EXCLUDED:
            d = read(folder/'receipt.json')
            quarantined(d)
            need(read(folder/'attempt.json')==tag and read(folder/'replay.lock')==tag['key'] and
                 read(folder/'replay.json')==dict(key=tag['key'],digest=d['replay']),'missing replay')
        else:
            d = inspect(root,i)
        need(sha(encode(d))==pin,'prior receipt changed')
        data.append(d)
    return data


def resume(root,group,gpu,worker_python,dependencies):
    todo = remaining(group)
    prior_rows = previous(root,GROUPS[group])
    need(all(not (root/p.ticket(i)['key']).exists() for i in todo),'unresolved or issued action')
    session = root/f'resume-{group}'
    session.mkdir()
    save(session/'assigned.json',dict(roster=p.locked()[1],slots=todo,prior_sha256=sha(encode(prior_rows))))
    need(configure(session)==prior()['stack'] and verify_assets()==124,'runtime drift')
    with base.sim.exclusive_device(gpu) as egl, base.sim.policy_worker(gate.ENTRY,worker_python,dependencies) as client:
        profile = gate.profile(client,gpu)
        save(session/'synthetic.json',profile)
        need(sha(encode(profile))==p.ref.PROFILE,'different response layer')
        print('PROFILE',p.ref.PROFILE,flush=True)
        for i in todo:
            run.run_one(root,i,client,egl,gpu)
    docs = [inspect(root,i) for i in todo]
    if len(todo)==4:
        print('PAIRS',group,run.pairs(group,docs),flush=True)
    save(session/'receipts.json',docs)
    save(session/'complete.json',sha(encode(docs)))
    print('SEALED',group,len(docs),sha(encode(docs)),flush=True)


def merge(root,s):
    rows = previous(root,s)
    for group in GROUPS:
        if GROUPS[group]!=s:
            continue
        session = root/f'resume-{group}'
        todo = remaining(group)
        docs = [inspect(root,i) for i in todo]
        need(read(session/'assigned.json')==dict(roster=p.locked()[1],slots=todo,prior_sha256=sha(encode(rows[:len(PRIOR[s])])))
             and sha(encode(read(session/'synthetic.json')))==p.ref.PROFILE and
             read(session/'complete.json')==sha(encode(docs)) and docs==read(session/'receipts.json'),'incomplete resume')
        rows.extend(docs)
    need([d['ticket']['slot'] for d in rows]==p.slots(s),'incomplete original denominator')
    save(root/f'interrupted{s}.json',rows)
    print('ACCOUNTED',len(rows),sha(encode(rows)),'quarantined:',[i for i in PRIOR[s] if i in EXCLUDED])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--root',type=Path,required=True)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--merge',type=int,choices=PRIOR)
    mode.add_argument('--group',type=int,choices=GROUPS)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--worker-python',type=Path)
    ap.add_argument('--dependencies')
    args = ap.parse_args()
    if args.merge:
        merge(args.root.resolve(),args.merge)
    else:
        need(args.gpu is not None and args.worker_python and args.dependencies,'missing worker')
        resume(args.root.resolve(),args.group,args.gpu,args.worker_python,args.dependencies)
