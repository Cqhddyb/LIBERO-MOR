"""One-way reservations for whole, unissued shards on the screened secondary renderer.

No network or credentials here. The trusted orchestrator must read back the source
reservation *before* copying its exact bytes to the single destination directory.
No release/retry operation exists. A partial reservation requires manual audit.
"""
import argparse
from pathlib import Path

import card201 as card
import screen201 as screen
from card201 import p, resume, run, read, save, need, encode, sha, HERE

GATE = 'f6858f23d335c6dc3e7656238f1aa004dfaf344ca0e7df6ece3f32832682acd9'
PARTS = (6,7,8)


def roster():
    need(screen.audit(read(HERE/'screen.json'))==GATE,'missing equivalence proof')
    parts = card.load()
    evidence,bindings = card.unpack({s:parts[s] for s in range(-1,6)})
    need(bindings['-1']==resume.PILOT and card.rejected()==[4,22,68],'prior gate drift')
    pending = {i for i in range(136) if i not in evidence and i not in card.withheld()
               and p.anchor(i)['prior_return'] is None}
    planned = {str(s):[p.ticket(i) for i in p.slots(s)] for s in PARTS}
    ids = [t['slot'] for tickets in planned.values() for t in tickets]
    need(len(ids)==len(pending)==38 and set(ids)==pending and all(i^1 in pending for i in ids)
         and len({p.ticket(i)['key'] for i in ids})==38
         and [i for i in ids if p.ticket(i)['mode']=='views_only']==[135,41],'incomplete or recycled pair')
    return dict(schema='rua-201-handoff-v1',plan=run.PLAN,screen=GATE,prior=bindings,
                quarantine=card.withheld(),parts=planned)


def contract(s):
    need(type(s) is int and s in PARTS,'unregistered shard')
    doc = read(HERE/'handoff.json')
    need(sha(encode(doc))=='f4c6e45ea97a344e564357840afc9715fb201b411983784fc4b7957962c8b05e' and
         encode(doc)==encode(roster()),'unbound authorization')
    return dict(transfer=sha(encode(doc)),shard=s,tickets=doc['parts'][str(s)])


def reserve(root,doc):
    """Run at the original host, in its existing session directory (not a new copy)."""
    need(encode(doc)==encode(contract(doc['shard'])),'incorrect ticket list')
    source = root/'episodes'
    s = doc['shard']
    lock = root/f's{s}.lock'
    need(source.is_dir() and not source.is_symlink() and
         all(not (root/f's{s}.{ext}').exists() for ext in ('out','exit','lock')) and
         not (source/f'session-{s}').exists(),'source not idle')
    paths = [source/t['key'] for t in doc['tickets']]
    need(all(not path.exists() for path in paths),'reserved ticket')
    lock.mkdir()
    for path in paths:
        path.mkdir()
        save(path/'forwarded.json',sha(encode(doc)))
    save(lock/'forwarded.json',doc)
    return verify_source(root,doc)


def verify_source(root,doc):
    lock = root/f"s{doc['shard']}.lock"
    need({f.name for f in lock.iterdir()}=={'forwarded.json'} and
         encode(read(lock/'forwarded.json'))==encode(doc),'source receipt mismatch')
    for t in doc['tickets']:
        path = root/'episodes'/t['key']
        need({f.name for f in path.iterdir()}=={'forwarded.json'} and
             read(path/'forwarded.json')==sha(encode(doc)),'incomplete or previously used ticket')
    return sha(encode(doc))


def receive(root,s):
    doc = contract(s)
    need(encode(read(root/f'forwarded-{s}.json'))==encode(doc),'wrong transferred grant')
    need(not (root/f'session-{s}').exists() and all(not (root/t['key']).exists() for t in doc['tickets']),
         'attempt or ambiguous session')
    return sha(encode(doc))


def main(a):
    if a.freeze:
        doc = roster()
        save(HERE/'handoff.json',doc)
        print(sha(encode(doc)))
    elif a.reserve or a.verify:
        doc = contract(a.shard)
        print((reserve if a.reserve else verify_source)(a.reserve or a.verify,doc))
    else:
        need(a.gpu is not None and screen.device(a.gpu)==screen.HARDWARE,'hardware mismatch')
        need(a.pilot==resume.PILOT,'wrong initial pilot')
        pin = receive(a.run,a.shard)
        print('handoff',pin,flush=True)
        run.run(a)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',action='store_true')
    for name in ('reserve','verify','run'):
        mode.add_argument('--'+name,type=Path)
    for name in p.POLICIES:
        ap.add_argument('--'+name,type=Path)
    ap.add_argument('--pilot')
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--shard',type=int,choices=PARTS)
    main(ap.parse_args())
