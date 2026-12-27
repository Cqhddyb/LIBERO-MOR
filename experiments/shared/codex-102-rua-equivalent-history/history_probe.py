"""Hold the tick-240 views, opening, past actions and current intent fixed; vary the instruction history."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'codex-100-rua-atlas-8b-live'))
import card as online
from feedback import HERE as FIXED, encode, forks, need, sha, wire
from run import run_packets, write

PROTOCOL = 'codex-102-rua-equivalent-history-v1'
PARENT = 'f8ed1a3f2a582013eac2cd3d3468e46463a571373ab2252f2ce1d147143cf763'
INPUT_PIN = '09acd8a9370105f3b7dfebf33bc1af329f408e1f06cc2f7fb1bdf8e140d7236d'
SIDES = ('normal', 'fault')
ARMS = ('keep', 'correction')


def equivalent(meta):
    """Flip both the initially requested destination and the subsequent update."""
    wire.text(meta)
    need(meta['stage'] == 2, 'only the pre-release question is allowed')
    at = wire.ORDERS.index(meta['instruction'])
    switch = wire.UPDATES.index(meta['update'])
    final = (at % 2) ^ switch
    expected = [wire.OPTIONS[0][at//2], wire.OPTIONS[1][final]]
    need(meta['history'] == expected, 'ineligible action history')
    other = dict(meta, instruction=wire.ORDERS[at ^ 1], update=wire.UPDATES[1-switch])
    need(wire.text(meta) != wire.text(other), 'no-op rewrite')
    return other


def source():
    report = online.build(list(online.PANELS))
    need(sha(encode(report)+b'\n') == PARENT and
         report == json.loads((online.HERE/'card.json').read_bytes()), '100 ledger drift')
    fixed = json.loads((FIXED/'decisions.json').read_bytes())
    reserved = {r['identity'] for r in fixed['inputs']}
    reserved_packets = {r['query'] for r in fixed['inputs']}
    all_records = []
    for part in online.PANELS:
        blob = (online.HERE/(part+'.json.gz')).read_bytes()
        need(sha(blob) == report['sources'][part]['online_8b'], 'changed physical panel')
        all_records.extend(json.loads(gzip.decompress(blob))['records'])
    for r in all_records:
        q = r['queries'][2]
        reserved.add(sha(encode([q['prompt'],r['row']['online']['decisions'][2]['rgb']])))
        reserved_packets.add(q['reply']['query'])
    selected = []
    for start in range(0,len(all_records),2):
        a,b = [r['row'] for r in all_records[start:start+2]]
        if forks.reason(a,b) != 'eligible':
            continue
        for offset, side in enumerate(SIDES):
            i = start+offset
            case, row = online.PLAN[i], all_records[i]['row']
            d = row['online']['decisions'][2]
            meta = case.meta(online.live.words(row)[:2], d['opening'])
            alt = equivalent(meta)
            need(equivalent(alt) == meta, 'non-reversible history')
            prompt = sha(wire.text(alt).encode())
            key = sha(encode([prompt,d['rgb']]))
            need(key not in reserved, 'new request duplicates another prompt/image pair')
            reserved.add(key)
            desc = dict(parent=row['key'], index=i, init=row['init'], goal=row['goal'], side=side,
                        original=ARMS[int(row['switch'])], original_query=d['reply']['query'],
                        prefix=row['physical']['prefixes']['240'], rgb=d['rgb'], opening=d['opening'],
                        prompt=prompt, identity=key)
            selected.append((desc,meta,alt,d['reply']['choice']))
    need(len(selected)==36 and Counter(d['original'] for d,*_ in selected)==dict(keep=18,correction=18),
         'incorrect eligibility or direction')
    return selected, reserved_packets


def make_packet(raw, desc, meta, alt):
    need(sha(raw)==desc['original_query'], 'unverified private input')
    stage, _, rgb = wire.unpack(raw)
    need(stage==2 and wire.pack(meta,rgb)==raw and online.live.rgb_pins(rgb)==desc['rgb'], 'source pixels or prompt')
    need(alt==equivalent(meta) and sha(wire.text(alt).encode())==desc['prompt'], 'different rewrite')
    return wire.pack(alt,rgb)


def prepare(folder):
    selected, used = source()
    rows, packets = [], {}
    for desc, meta, alt, _ in selected:
        raw = (folder/(desc['original_query']+'.bin')).read_bytes()
        packet = make_packet(raw,desc,meta,alt)
        query = sha(packet)
        need(query not in used, 'duplicate full request')
        used.add(query)
        packets[desc['identity']] = packet
        rows.append(dict(desc,query=query))
    need(len(packets)==len(rows)==36, 'missing requests')
    return dict(protocol=PROTOCOL, parent=PARENT, rows=rows), packets


def frozen():
    doc = json.loads((HERE/'inputs.json').read_bytes())
    need(doc['protocol']==PROTOCOL and doc['parent']==PARENT and
         sha(encode(doc)+b'\n')==INPUT_PIN, 'wrong input freeze')
    return doc


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('packets',type=Path,help='private 100 packets named by the original request digest')
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--run',type=Path,help='directory for new receipts')
    ap.add_argument('--launcher',type=Path,help='trusted offline inference command, a private JSON array')
    args = ap.parse_args()
    doc, packets = prepare(args.packets)
    if args.freeze:
        write(HERE/'inputs.json',doc)
    need(doc==frozen(), 'public commitment mismatch')
    print('verified new input count and commitment',len(packets),sha(encode(doc)+b'\n'),flush=True)
    if args.run:
        need(args.launcher is not None, 'missing offline launcher')
        command = json.loads(args.launcher.read_bytes())
        need(isinstance(command,list) and command and all(isinstance(a,str) for a in command),'launcher type')
        run_packets(packets,args.run,command)
