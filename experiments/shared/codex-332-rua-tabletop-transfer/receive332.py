"""Check a transfer block against the two independent recorders. Do not expose a partial score."""
import argparse
import json
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-330-rua-tabletop-paired-peers')]
import block332 as b
from block332 import need, pin
import audit330 as large
import score300
from check332 import CONTROLS


def profile(label):
    need(label in b.PEERS,'unknown participant')
    mod = large if label=='8B' else large.small
    anchor = mod.gate(b.pilot.archive(mod.HERE/'gate.json.gz'))
    need(anchor==b.ANCHORS[label] and mod.enrollment(anchor)['config']==b.parent(label)['config'],
         'different pilot or worker profile')
    return mod


@lru_cache(None)
def reference():
    rows = b.r.panel.read(b.r.reference.HERE/'rest.json.gz')
    need(pin(rows)==CONTROLS,'wrong physical bank')
    return rows


def receive(ledger,worker,receipt,lock,seal):
    need(pin(receipt)==seal and set(receipt)=={'gate','worker','ledger','plan','calls','offset_ns'} and
         receipt['ledger']==pin(ledger) and set(ledger)=={'plan','records','digest'} and
         pin(ledger['records'])==ledger['digest'] and receipt['plan']==lock and
         set(worker)=={'gate','calls'} and receipt['worker']==pin(worker) and receipt['gate']==pin(worker['gate']),
         'wrong block or receipts')
    plan = ledger['plan']
    label = b.check(plan,lock)
    mod = profile(label)
    mod.gate(worker['gate'],plan['anchor'])
    rows = ledger['records']
    grants,traffic = b.validate(plan,rows)
    stats = large.small.align(rows,worker['calls'])
    need(traffic['peer_calls']==receipt['calls']==stats['count'] and
         stats['exchange_ns']==traffic['peer_exchange_within_wait_ns']<=traffic['host_wait_ns'],
         'unreconciled worker clock')
    ticks = sum(r['replay']['ticks'] for r in rows)
    timing = score300.timing(rows,worker)
    intervals = large.small.offsets(receipt['offset_ns'],dict(timing=timing))
    need(timing['sim']['total']==ticks*50_000_000 and timing['wait_ns']['total']==traffic['host_wait_ns']
         and timing['worker_per_call']['total']==stats['service_within_exchange_ns'],'unreconciled totals')
    # Only now join to privately unavailable physical controls. No selection or outcome totals.
    bank = reference()
    for i,row in zip(plan['ids'],rows,strict=True):
        first = 4*(i//2)
        b.pilot.fresh.control(b.inputs()[i][0],row,bank[first:first+4])
    return dict(schema='tabletop-block-verified-v1',parent=plan['parent'],participant=label,block=plan['block'],
                plan=lock,receipt=seal,ledger=receipt['ledger'],worker=receipt['worker'],positions=len(rows),
                grants=grants,ticks=ticks,calls=stats,sim_ns=timing['sim']['total'],wait_ns=traffic['host_wait_ns'],
                control_wall_ns=timing['control_wall']['total'],intervals_ns=intervals,participant_score=None)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder',type=Path)
    cli.add_argument('--plan',required=True)
    cli.add_argument('--seal',required=True)
    cli.add_argument('--verify',type=Path)
    args = cli.parse_args()
    report = receive(*large.read(args.folder),args.plan,args.seal)
    if args.verify:
        large.public.verify(report,args.verify)
    print(json.dumps(report,sort_keys=True,allow_nan=False))


if __name__=='__main__':
    main()
