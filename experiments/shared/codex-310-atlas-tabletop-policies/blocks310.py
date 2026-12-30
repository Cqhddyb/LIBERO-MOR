"""Read-only, ordered blocks of Atlas 310. A partial chain never exposes headline scores."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import receipt310 as audit
from receipt310 import BLOCKS, PLAN, DEVICE, EVENTS, locked, read, require, pin, digest

PILOT = {'first':'5b4101eb181138241e68f5cf8eaf49249cd9192cb540d0934f90de349a3cce66',
         'pilot_tail':'bbcd63b2fe739c2207423e10ec71cb3d3a479b2e828f3c6e4fde492853c8e955'}
SPANS = ((8,88),(88,168),(168,248),(248,328))


def indices(number):
    require(type(number) is int and 0<=number<len(SPANS),'unknown block')
    require(locked()['parts']['remaining']==[8,328] and
            [i for span in SPANS for i in range(*span)]==list(range(8,328)), 'changed scope')
    return range(*SPANS[number])


def parent(pins):
    require(type(pins) is list and len(pins)<=len(SPANS) and all(digest(h) for h in pins) and
            len(set(pins+list(PILOT.values())))==len(pins)+2,'invalid previous ledgers')
    return pin(dict(plan=PLAN,pilot=PILOT,blocks=pins))


def assignment(name,number,pins):
    ids = indices(number)
    require(name in BLOCKS and len(pins)==number,'wrong policy or chain length')
    tickets = [audit.tag(name,i) for i in ids]
    require(len(tickets)==len({t['key'] for t in tickets})==80,'duplicate trial')
    return dict(policy=name,roster=PLAN,hardware=DEVICE,audit=EVENTS,part='remaining',block=number,
                span=list(SPANS[number]),previous=parent(pins),tickets_sha256=pin(tickets))


def paired(number,rows,pins):
    """Check the original candidate rows by global index, never renumber a batch."""
    ids = indices(number)
    require(type(rows) is dict and set(rows)==set(BLOCKS),'need both policies')
    events,first,calls,permits = {},{},{},{}
    for m in BLOCKS:
        grant = assignment(m,number,pins)
        permits[m] = pin(grant)
        seq = rows[m]
        require(type(seq) is list and len(seq)==len(ids),'incomplete batch')
        events[m] = [audit.check(m,i,r) for i,r in zip(ids,seq,strict=True)]
        require(pin([r['ticket'] for r in seq])==grant['tickets_sha256'],'changed assignment')
        calls[m] = sum(len(r['inputs']) for r in seq)
        for i,r in zip(ids,seq,strict=True):
            packet = r['inputs'][0]
            require(first.setdefault(str(i),packet)==packet,'different first input across policies')
    require(len(set(first.values()))==len(ids),'duplicate first packet')
    ledger = pin(rows)
    return dict(block=number,positions=len(ids),previous=parent(pins),chain=parent(pins+[ledger]),
                ledger=ledger,permits=permits,first=pin(first),events=pin(events),calls=calls,score=None)


def validate(pilot,batches,pins):
    require(type(pilot) is dict and set(pilot)==set(PILOT) and len(batches)==len(pins)<=len(SPANS),
            'wrong panel length')
    parent(pins)
    for label,expected in PILOT.items():
        require(pin(pilot[label])==expected==audit.paired(label,pilot[label])['ledger'],'changed pilot')
    reports = []
    packets = {r['inputs'][0] for name in PILOT for r in pilot[name]['molmo']}
    require(len(packets)==8,'duplicate pilot packet')
    for number,(batch,expected) in enumerate(zip(batches,pins,strict=True)):
        require(pin(batch)==expected,'untrusted ledger')
        reports.append(paired(number,batch,pins[:number]))
        packets.update(r['inputs'][0] for r in batch['molmo'])
        require(len(packets)==SPANS[number][1],'repeated first packet between blocks')
    return dict(plan=PLAN,pilot=PILOT,blocks=reports,chain=parent(pins),positions_per_policy=len(packets),score=None)


def assemble(pilot,batches,pins):
    """Only a complete chain can be given to the original, unmodified card reader."""
    require(len(batches)==len(SPANS),'partial panel cannot be scored')
    validate(pilot,batches,pins)
    rows = {m:[r for batch in batches for r in batch[m]] for m in BLOCKS}
    audit.paired('remaining',rows)
    return dict(pilot,remaining=rows)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pin',action='append',default=[],help='trusted joint block digest, in order')
    args = cli.parse_args()
    parent(args.pin)
    data = {k:read(HERE/(k+'.json.gz')) for k in PILOT}
    batches = [read(HERE/f'group{i}.json.gz') for i in range(len(args.pin))]
    print(json.dumps(validate(data,batches,args.pin),sort_keys=True))
