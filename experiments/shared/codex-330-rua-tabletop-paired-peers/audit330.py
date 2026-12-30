"""Reproduce the CPU 8B identity from the CPU 2B bundle. Neither GPU gates nor GPU results apply."""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-329-rua-tabletop-small-peer')]
import audit329 as small
from audit329 import t,public,need,pin,sha,codec,RELAY

SNAPSHOT = '611e97f3f5c029ccc5f7d99bc6a74f27abfaf90c8875956e186d53defbd0d44e'
REVISION = '0c351dd01ed87e9c1b53cbc748cba10e6187ff3b'
SOURCE = '3927a363b1503465111617d16e028e79c599a3ddace5214a610a5edef18daabe'
SCHEMA = 'tabletop-composed-8b-cpu-v1'


def files():
    need(pin(small.profile())==SOURCE,'small worker changed')
    raw = small.files()
    official = small.transport.files()
    spec = json.loads(official['snapshot.json'])
    need(pin(spec)==SNAPSHOT and spec['revision']==REVISION and len(spec['files'])==14 and
         raw['codec320.py']==official['worker320.py'],'wrong checkpoint or protocol')
    for old,new in [(small.small.SNAPSHOT,SNAPSHOT),(small.small.REVISION,REVISION),
                    (small.profile()['schema'],SCHEMA)]:
        src = raw['worker329.py']
        need(src.count(old.encode())==1,'ambiguous source substitution')
        raw['worker329.py'] = src.replace(old.encode(),new.encode())
    raw.update({k:official[k] for k in ('infer283.py','snapshot.json')})
    return raw


def profile():
    return dict(small.small.profile(files()),schema=SCHEMA,revision=REVISION,snapshot=SNAPSHOT)


def gate(doc,anchor=None):
    checked = small.small.qualify(codec,profile(),doc['checks'])
    need(pin(checked)==pin(doc) and (anchor is None or checked['anchor']==anchor),'different 8B CPU gate')
    return checked['anchor']


def enrollment(anchor):
    need(t.h.valid(anchor) and sha((t.HERE/'relay322.py').read_bytes().replace(b'\r\n',b'\n'))==RELAY,
         'invalid communication anchor or relay')
    return t.make_plan(pin(dict(profile=profile(),communication=anchor)),RELAY)


def report(ledger,worker,receipt,seal,anchor):
    plan = enrollment(anchor)
    need(pin(receipt)==seal and set(receipt)=={'gate','worker','ledger','plan','calls','offset_ns'} and
         set(worker)=={'gate','calls'} and receipt['worker']==pin(worker) and receipt['gate']==pin(worker['gate'])
         and receipt['plan']==pin(plan)==pin(ledger['plan']),'wrong registration, participant or seal')
    gate(worker['gate'],anchor)
    result = public.participant(ledger,receipt['plan'],receipt['ledger'])
    host = result['host']
    stats = small.align(ledger['records'],worker['calls'])
    need(stats['count']==receipt['calls']==host['adapter']['peer_calls'] and
         stats['distinct']==host['distinct_inner'] and stats['repeat']==host['repeated_inner'] and
         stats['exchange_ns']==host['adapter']['peer_exchange_within_wait_ns']<=host['adapter']['host_wait_ns'],
         'unreconciled host and worker')
    return dict(schema='rua-tabletop-8b-joined-v1',seal=seal,anchor=anchor,worker=receipt['worker'],
                public_report=pin(result),calls=stats,intervals_ns=small.offsets(receipt['offset_ns'],host),
                participant=result)


def read(folder):
    return tuple(t.archive(folder/k) for k in ('ledger.json.gz','worker.json.gz','receipt.json.gz'))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='mode',required=True)
    prep = modes.add_parser('prepare')
    prep.add_argument('folder',type=Path)
    test = modes.add_parser('gate')
    test.add_argument('record',type=Path)
    for mode in ('verify','pair'):
        cmd = modes.add_parser(mode)
        cmd.add_argument('folder',type=Path)
        cmd.add_argument('--seal',required=True)
        cmd.add_argument('--anchor',required=True)
        if mode=='pair':
            cmd.add_argument('--small',type=Path,required=True)
            cmd.add_argument('--small-seal',required=True)
            cmd.add_argument('--small-anchor',required=True)
            cmd.add_argument('--verify',type=Path)
    args = cli.parse_args()
    if args.mode=='prepare':
        args.folder.mkdir(mode=0o700)
        for k,raw in files().items():
            with (args.folder/k).open('xb') as dest:
                dest.write(raw)
        print(pin(profile()))
    elif args.mode=='gate':
        anchor = gate(t.archive(args.record))
        print(anchor,pin(enrollment(anchor)))
    elif args.mode=='verify':
        card = report(*read(args.folder),args.seal,args.anchor)
        public.verify(card,args.folder/'card.json')
        print(*public.describe_participant(card['participant']),sep='\n')
        print('Matched worker evidence (not pure compute):',card['calls'])
        print('Report SHA-256:',pin(card))
    else:
        from pairs330 import compare
        result = compare(read(args.small),read(args.folder),args.small_seal,args.seal,
                         args.small_anchor,args.anchor)
        if args.verify:
            public.verify(result,args.verify)
        print(json.dumps(result,sort_keys=True,indent=2,allow_nan=False))


if __name__=='__main__':
    main()
