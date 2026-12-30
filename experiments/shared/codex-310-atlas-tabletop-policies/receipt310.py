"""Read immutable two-policy panels. Never issue a ticket, recover a missing trial or rerun a model."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-245-atlas-native-complement'))
from independent245 import BLOCKS, DEVICE, N, clock, digest, outcome, pin, read, require

PLAN = '63d635531718a74c716f875f10c8e91930398cab46cadf9c3376135f117f509f'
EVENTS = '96470dff387bee2d362000e74f33772be7b4f9e1253af1d569d42c65dc0e84be'


@lru_cache(None)
def locked():
    doc = read(HERE/'plan.json.gz')
    require(pin(doc)==PLAN and len(doc['rows'])==328 and doc['authorized'] is False and
            doc['score'] is None and doc['action_ticks']==N and doc['control_hz']==20 and
            {m:p['horizon'] for m,p in doc['profiles'].items()}==BLOCKS,'not the frozen registration')
    return doc


def tag(model,i):
    doc = locked()
    require(model in BLOCKS and type(i) is int and 0<=i<len(doc['rows']),'invalid position')
    r = doc['rows'][i]
    return dict(index=i,key=r['keys'][model],policy=model,profile=doc['profiles'][model]['profile'],
                roster=PLAN,proof=pin(r),request=r['request'])


def check(model,i,row):
    ticket = tag(model,i)
    ref = locked()['rows'][i]
    require(type(row) is dict and set(row)==set('ticket hardware exclusive_at_end physical online replay inputs chunks initial'.split())
            and pin(row['ticket'])==pin(ticket) and row['hardware']==DEVICE and row['exclusive_at_end'] is True,
            'ticket or device mismatch')
    x = row['physical']
    require(set(x)=={'commands','states','end','streams','close_segments'} and
            all(digest(x[k]) for k in ('commands','states','end')) and row['replay']==pin(x),'physical replay')
    starts = x['close_segments']
    require(type(starts) is list and all(type(t) is int and 3<=t<=N for t in starts) and
            all(t-s>=6 for s,t in zip(starts,starts[1:])),'invalid close events')
    h = BLOCKS[model]
    used = [min(h,N-t) for t in range(0,N,h)]
    packets,chunks = row['inputs'],row['chunks']
    require(type(packets) is list and len(packets)==len(used) and all(map(digest,packets)) and
            set(chunks)=={'used','native','submitted'} and pin(chunks['used'])==pin(used) and
            digest(chunks['native']) and chunks['submitted']==x['commands'] and
            (N%h or chunks['native']==x['commands']),'native transport mismatch')
    require(pin(row['initial'])==pin(dict(reset=ref['expected'],before=packets[0],after=packets[0])),
            'first packet, cached render or reset mismatch')
    # The independent reader only takes literal entity names and the two assignments;
    # the location remains the registered tabletop. No low-surface lookup here.
    result = outcome(dict(layer='sorting',arena=ref['arena'],scene=ref['scene'],goal=ref['goal'],
                          receivers=['wooden_tray','basket']),x['streams'])
    clock(row['online'],h,result['first_strict'])
    return result


def paired(part,rows):
    doc = locked()
    require(part in doc['parts'] and type(rows) is dict and set(rows)==set(BLOCKS),'panel missing')
    ids = list(range(*doc['parts'][part]))
    first,flags,calls = {},{},{}
    for model in BLOCKS:
        batch = rows[model]
        require(type(batch) is list and len(batch)==len(ids),'partial or repeated trial')
        flags[model] = []
        for i,row in zip(ids,batch,strict=True):
            flags[model].append(check(model,i,row))
            v = row['inputs'][0]
            require(first.setdefault(str(i),v)==v,'different first input across policies')
        calls[model] = sum(len(x['inputs']) for x in batch)
    require(len(set(first.values()))==len(ids),'indistinguishable first packets')
    return dict(plan=PLAN,part=part,positions=len(ids),ledger=pin(rows),first=pin(first),events=pin(flags),
                calls=calls,score=None)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('part',choices=locked()['parts'])
    cli.add_argument('path',type=Path)
    cli.add_argument('--pin',required=True)
    args = cli.parse_args()
    rows = read(args.path)
    require(pin(rows)==args.pin,'untrusted ledger')
    print(json.dumps(paired(args.part,rows),sort_keys=True))
