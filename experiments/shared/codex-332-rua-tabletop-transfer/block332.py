"""Transfer controller enrollment. No evaluator outputs or model imports on this path."""
import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import roster332 as r
from roster332 import inputs, pin, need, h, pilot
from vla_diag_rua_tabletop_participant import bridge, wire, v1, verify_camera

VERSION = 'tabletop-transfer-composed-v1'
PANEL = '9cf681cac4856e0d892fe7d202cd275fb61c318c2a94953f94ac3e63bb644b07'
SCHEDULE = '42287fa1250b987250883b7bccf57c1f13fd36dc162fc9e18d9b5eed44e49026'
RELAY = '9ead6730c1ae189200375598ac8336e41a97f3e1756c156e01b39de93a2a2381'
ANCHORS = {'8B':'3ab69ba37bfde0ed1aaacbd860dd42b1e00757f9c794c8981a2e425306c7bf0a',
           '2B':'e4ea4ed9efd614eec7e942d63bb4b3989e9e928e3986da1b4deaff98eec79d77'}
PEERS = {'8B':'d972f88db94291f64cc80418fdb426bba3a12e47f93ae13d6fdee57233ac6504',
         '2B':'62885b51d4ada0c7e53c1cc71d6e40b3141a5c90783187257b9b1baf13a719d2'}


def source(p):
    return p.read_bytes().replace(b'\r\n',b'\n')


def host_source():
    """Keep the original execution and replay logic intact. Change only roster binding and label."""
    raw = source(pilot.HERE/'host322.py')
    need(h.sha(raw)=='50797e83d69570184634e5c36ee1b8e052ceb4c13ded14c64679a4fd11c4c70d','wrong host source')
    edits = [(b'import vla_diag_rua_tabletop_participant as entry',b'import block332 as entry',1),
             (b"print('PILOT',entry.PANEL",b"print('TRANSFER',entry.PANEL",1),
             (b'entry.freeze(identity,peer)',b"entry.freeze(plan['block'],identity,peer)",3)]
    for before,after,count in edits:
        need(raw.count(before)==count,'ambiguous host source')
        raw = raw.replace(before,after)
    return raw


def protocol():
    need(pilot.protocol()=='1af73b522e4ba3df9ca83e1f11b8781d5b4a842f1b82265890ace0659cd847af','pilot drift')
    return pin([pilot.protocol(),h.sha(source(Path(__file__))),h.sha(source(Path(r.__file__))),h.sha(host_source())])


@lru_cache(None)
def schedule():
    doc = r.blocks(inputs())
    need(doc['roster']==PANEL and pin(doc)==SCHEDULE==pin(r.panel.read(HERE/'blocks.json')),'changed schedule')
    return doc


def parent(label):
    need(label in PEERS,'not an enrolled CPU participant')
    config = bridge.manifest('composed','direct',PEERS[label],RELAY)
    return dict(schema=VERSION,protocol=protocol(),panel='four-table-transfer',roster=PANEL,schedule=SCHEDULE,
                config=config,anchor=ANCHORS[label],positions=640,blocks=40,hz=20,boundaries=[280,560,840],
                timeout_s=120,camera='two-fresh-pairs-per-question',worker_receipts=True)


def plan_for(label,block):
    ids = list(r.ids(block))
    p = parent(label)
    batch = schedule()['blocks'][block]
    need(pin([inputs()[i][0] for i in ids])==batch['digest'],'unregistered input block')
    return dict(p,parent=pin(p),block=block,ids=ids,questions=batch['digest'])


def freeze(block,identity,peer):
    need(identity in PEERS.values(),'unregistered participant')
    label = next(k for k,v in PEERS.items() if v==identity)
    plan = plan_for(label,block)
    need(bridge.freeze('composed','direct',identity,peer)==plan['config'],'changed relay')
    return plan


def check(plan,seal):
    need(plan['config']['participant'] in PEERS.values(),'incorrect enrollment')
    label = next(k for k,v in PEERS.items() if v==plan['config']['participant'])
    need(pin(plan)==seal==pin(plan_for(label,plan['block'])),'wrong transfer plan')
    return label


def validate(plan,rows):
    check(plan,pin(plan))
    need(type(rows) is list and len(rows)==r.SIZE,'incomplete block')
    events = []
    for i,row in zip(plan['ids'],rows,strict=True):
        q,_,j = inputs()[i]
        need(set(row)=={'index','registration','receipt','reset_ns','elapsed_ns','physical','camera','replay','events'}
             and row['registration']['state']==j['end'],'wrong reset or properties')
        v1.validate(q,plan,row)
        verify_camera(row)
        for d,e in zip(row['receipt']['decisions'],row['events'],strict=True):
            need(d['wait_ns']<=plan['timeout_s']*10**9 and all(c['wait_ns']<=
                 plan['config']['seconds_per_inner_exchange']*10**9 for c in e['calls']),'response timeout')
        events.extend(row['events'])
    grants = bridge.packet.handbacks(rows)
    traffic = bridge.verify(rows,events,plan['config'])
    ticks = sum(row['replay']['ticks'] for row in rows)
    need(grants['positions']==16 and grants['returned_on_tick']==grants['issued'] and ticks==280*grants['issued']
         and traffic['outer_questions']==32-grants['first_invalid'] and
         traffic['peer_calls']==48-grants['first_invalid'],'unaccounted actions or questions')
    return grants,traffic


def host():
    path = HERE/'host332.py'
    need(path.resolve(strict=True)==path and source(path)==host_source(),'altered derived host')
    import host332
    need(Path(host332.__file__).resolve()==path,'host shadowed')
    return host332


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest='mode',required=True)
    show = modes.add_parser('plan')
    show.add_argument('label',choices=PEERS)
    prep = modes.add_parser('prepare')
    prep.add_argument('dest',type=Path)
    create = modes.add_parser('freeze')
    create.add_argument('--label',required=True,choices=PEERS)
    create.add_argument('--block',required=True,type=int)
    run = modes.add_parser('run')
    run.add_argument('--plan',required=True)
    for mode in (create,run):
        mode.add_argument('--out',type=Path,required=True)
        mode.add_argument('--peer',type=Path,required=True)
    args = cli.parse_args()
    if args.mode=='prepare':
        with args.dest.open('xb') as out:
            out.write(host_source())
    elif args.mode=='plan':
        print('Parent',pin(parent(args.label)))
        for i in range(r.BLOCKS):
            print(i,pin(plan_for(args.label,i)))
    elif args.mode=='freeze':
        plan = freeze(args.block,PEERS[args.label],args.peer)
        args.out.mkdir(mode=0o700)
        wire.save(args.out/'plan.json',plan)
        print(pin(plan))
    else:
        root = args.out.resolve(strict=True)
        plan = v1.read(root/'plan.json')
        check(plan,args.plan)
        host().run(root,plan,args.peer)


if __name__=='__main__':
    main()
