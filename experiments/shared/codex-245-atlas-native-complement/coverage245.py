"""Recount complete pairs in the published prefix. No queue access and no interim scores."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from independent245 import BLOCKS, HERE, N, digest, indices, paired, pin, read, require, roster

PILOT = 'bb55576de352dd91b0213e0a4dd783017093b15fa754793779ee57856c8b1e42'


def extend(previous,shard,ledger):
    require(digest(previous) and digest(ledger) and type(shard) is int and 0<=shard<16,'invalid link')
    return pin(dict(parent=previous,shard=shard,ledger=ledger))


def inventory(root):
    files = [p for p in root.iterdir() if p.name.lower().endswith('.json.gz')]
    require(all(p.is_file() and not p.is_symlink() for p in files+[root/'native-pilot.json']),
            'missing or indirect receipt file')
    present = {p.name for p in files}
    expected = {(shard,policy):f'{policy}-shard{shard}.json.gz' for shard in range(16)
                for policy in BLOCKS}
    require(present<=set(expected.values()),'unknown shard file')
    length = len(present)//len(BLOCKS)
    require({v for (s,_),v in expected.items() if s<length}==present,'gap or incomplete pair')
    return length


def accepted(root,chain,append=None):
    """A trusted chain for the whole prefix, or the preceding chain and ONE new joint digest."""
    length = inventory(root)
    require(digest(chain) and (append is None or (length and digest(append))),'invalid external digest')
    result = {k:{} for k in BLOCKS}
    current = PILOT
    for s in range(-1,length):
        rows = (read(root/'native-pilot.json') if s<0 else
                {k:read(root/f'{k}-shard{s}.json.gz') for k in BLOCKS})
        report = paired(rows,s)
        require(report['score'] is None and report['slots']==indices(s),'invalid paired verification')
        if s<0:
            require(report['ledger']==PILOT,'unrecognised pilot')
        else:
            if append is not None and s==length-1:
                require(chain==current and append==report['ledger'],'unexpected parent or last pair')
            current = extend(current,s,report['ledger'])
        for k in BLOCKS:
            for i,row in zip(report['slots'],rows[k],strict=True):
                require(i not in result[k],'repeated request')
                result[k][i] = row
    require(append is not None or chain==current,'wrong receipt chain')
    return length,current,result


def coverage(root,chain,append=None):
    length,current,records = accepted(root,chain,append)
    doc = roster()
    slots = set(records['molmo'])
    require(slots==set(records['tbd']) and all(i^1 in slots for i in slots),'partial start')
    calls = {k:sum(len(row['inputs']) for row in rows.values()) for k,rows in records.items()}
    require(all(calls[k]==len(slots)*((N+h-1)//h) for k,h in BLOCKS.items()),'incomplete calls')
    starts = {doc['rows'][i]['start'] for i in slots}
    require(len(starts)*2==len(slots),'duplicate start')
    return dict(chain=current,paired_shards=length,includes_pilot=True,paired_requests=len(slots),
                paired_starts=len(starts),distinct_goals=len({doc['rows'][i]['semantic'] for i in slots}),
                calls=calls,missing_policy_receipts=2*(190-len(slots)),score=None)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--chain',required=True,help='published chain for the last accepted pair; pilot digest at zero')
    parser.add_argument('--append',help='accept exactly one more complete pair with this independently verified digest')
    args = parser.parse_args()
    print(json.dumps(coverage(HERE,args.chain,args.append),sort_keys=True))
