"""Check the published reconstruction or validate a new evaluator camera bank."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-138-rua-missing-aperture'))
import card138
from card138 import encode, need, sha, skill, tree, x
import vla_diag_rua_rebuild as b

PILOT_FILE = 'af4e825f16aab0e0ebcb8cbbbb6293fa23a432366d4004c08ea3b294ca41f438'


def validate(doc,full):
    n = 80 if full else 4
    estimates = doc['estimates']
    need(len(estimates)==(5 if full else 1),'incomplete layouts')
    for i,v in enumerate(estimates):
        need(type(v['tool_ns']) is int and v['tool_ns']>0 and
             v=={**b.room.ESTIMATES[i],'tool_ns':v['tool_ns']},'invalid fresh estimate')
    pins = [sha(encode(leaf)) for leaf in b.reference()[1][:n]]
    need(encode(doc)==encode(dict(protocol=b.PROTOCOL,reference=b.LEDGER,pilot=b.PILOT,estimates=estimates,
                                  receipts=pins)),'missing or reordered branches')


def check(archive=None,export=False):
    pilot = skill.read(HERE/'pilot.json',PILOT_FILE)
    full = skill.read(HERE/'complete.json')
    validate(pilot,False)
    validate(full,True)
    need(full['estimates'][:1]==pilot['estimates'] and full['receipts'][:4]==pilot['receipts'],'pilot replaced')
    bank = x.e.bank()
    need(len(bank.pixels)==135,'unexpected set of views')
    frames = tree.read_images(bank,archive) if archive is not None else None
    ledger = skill.read(card138.HERE/'responses.json')
    need(card138.summary(ledger)==card138.check(),'changed choices')
    packets = []
    for model in card138.MODELS:
        for part in ('pilot','rest'):
            log = ledger[model][part]
            need(x.verify(model,part,log,frames)==card138.GATE,'incorrect model binding')
            packets.extend((model,r['question'],r['packet']) for r in log['receipts'])
    need(len(packets)==len({(m,k) for m,k,_ in packets})==106,'unknown or duplicate inference receipt')
    result = dict(protocol=b.PROTOCOL,reference=b.LEDGER,complete=sha(encode(full)+b'\n'),
        layouts=len(full['estimates']),replays=len(full['receipts']),fresh_model_calls=0,
        distinct_camera_pairs=len(bank.pixels),camera_index=sha(encode(bank.pixels)),
        matched_packet_references=len(packets),distinct_packets=len({p for _,_,p in packets}),
        packets_sha256=sha(encode(packets)))
    if export:
        need(frames is not None,'newly rebuilt camera archive required')
        tree.save(HERE/'checks.json',result)
    need(skill.raw(HERE/'checks.json')==encode(result)+b'\n','published evidence mismatch')
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path,help='camera ZIP produced by the Tree-40 pack command')
    ap.add_argument('--export',action='store_true',help='once only, requires verified raw frames')
    args = ap.parse_args()
    print('Raw packet verification' if args.archive else 'Public receipt verification',check(args.archive,args.export))
