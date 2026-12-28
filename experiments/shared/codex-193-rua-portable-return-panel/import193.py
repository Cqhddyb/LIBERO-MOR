"""Round-trip the registered physical returns through the user schema, without running a worker."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-192-rua-learned-return-check'))
import card192 as original
import plan192 as plan
from card192 import encode, exam, need, read, save, sha
import vla_diag_rua_return_custom as interface

SOURCE = '6d56974e64dd9ae16168787fd27175a55f5196c40e1d94ad7d9e1ac97d0706ff'


def contact_union(counts):
    """Counts by body cannot in general be added: two fingers can touch two bodies at once."""
    need(type(counts) is dict and all(type(n) is int and 1<=n<=10 for n in counts.values()),'bad contact window')
    lo = max(counts.values(),default=0)
    need(lo==min(10,sum(counts.values())), 'cannot recover union of overlapping contact ticks')
    return lo


def physical_records():
    # Use the original receipt digests and checks; never use the selected label as evidence.
    out = {}
    for source,mod in [('tbd',plan.tbd),('molmo',plan.molmo)]:
        selected = {m['slot']:m for pair in plan.locked()[0]['pairs'] for m in pair['motions'] if m['source']==source}
        for s in range(-1,8):
            part = (read(mod.HERE/'pilot.json') if s<0 else
                    json.loads(gzip.decompress((mod.HERE/f'shard{s}.json.gz').read_bytes())))
            for slot,d in zip(mod.slots(s),part,strict=True):
                if slot not in selected:
                    continue
                mod.check(slot,d)
                r,m = d['result'],selected[slot]
                need(m['key']==r['key'] and m['key'] not in out and
                     sha(encode(r['physical']))==r['replay']==m['receipt'],'unbound original receipt')
                out[m['key']] = r['physical']
    need(len(out)==48,'missing physical evidence')
    return out


def manifest():
    records = physical_records()
    pairs = []
    for j,pair in enumerate(plan.locked()[0]['pairs']):
        group = []
        for i in (2*j,2*j+1):
            trial,proof,m = plan.task(i)
            physical = records[m['key']]
            process = physical['process']
            term = process['terminal']
            row = dict(instruction=trial.prompt,handover=sha(encode(proof)),motion=m['receipt'],
                       horizon=term['horizon'],strict_first=term['strict_first'],
                       window=physical['endpoint']['window'][plan.ATOMS.index(trial.goal)],
                       target_released=process['targets_released'],contact_ticks=contact_union(term['terminal_contact_steps']),
                       rgb=exam.frames()[i]['rgb'])
            need(row['handover']==pair['proof'] and interface.classify(row)==m['label'],'different physical verdict')
            group.append(row)
        pairs.append(group)
    return dict(schema=interface.VERSION,pairs=pairs)


def with_images(doc,archive,pin):
    """Local optional byte check. No files are written in the input or repository."""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        save(root/'pairs.json',doc)
        for digest,pixels in exam.images(archive).items():
            if digest!=interface.GRAY_PIN:
                with (root/(digest+'.rgb')).open('xb') as f:
                    f.write(pixels)
        return interface.prepare(root,pin)


def recount(archive=None):
    original_card = original.check()
    need(sha(encode(original_card))==SOURCE,'unexpected reference')
    doc = manifest()
    pin,pairs,qs = interface.registration(doc)
    need(pairs==exam.examples()[0] and qs==exam.frozen()[1],'visible question mismatch')
    # Without images, compare against the published packet commitments only, not the raw bytes.
    data = pin,pairs,qs,None,exam.packet_pins()
    if archive is not None:
        checked = with_images(doc,archive,pin)
        need(checked[:3]==data[:3] and checked[-1]==data[-1],'wire payload mismatch')
        data = checked
    a,b = original.load()
    card = interface.score(data,(a['rows']+b['rows'])[::-1])
    fields = ('questions','unique_gray','unique_invalid','all')
    need(all(encode(card[k])==encode(original_card['scores'][k]) for k in fields) and
         card['host_wait_ns']==original_card['host_wait_ns'],'different answers, timings or scoring')
    rows = [r for g in doc['pairs'] for r in g]
    return dict(schema='rua-own-returns-crosscheck-v1',source=SOURCE,pin=pin,observations=len(rows),
                starts=len({r['handover'] for r in rows}),contact_ticks=dict(Counter(str(r['contact_ticks']) for r in rows)),
                packet_commitments=sha(encode(data[-1])),new_calls=0,new_physical_trials=0,card=card)


def check(archive=None,write=False):
    result = recount(archive)
    target = HERE/'roundtrip.json'
    if write:
        need(archive is not None,'check actual images before creating the first receipt')
        save(target,result)
    need(encode(result)==encode(read(target)),'changed round trip')
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path)
    parser.add_argument('--write',action='store_true')
    args = parser.parse_args()
    receipt = check(**vars(args))
    print('with local RGB bytes' if args.archive else 'public digests, no RGB bytes')
    print(sha(encode(receipt)),receipt['pin'],receipt['contact_ticks'])
    print('questions',receipt['card']['questions'],'both orders',receipt['card']['all']['correct_both_orders'],
          'of',receipt['card']['all']['pairs'],'new robot trials',receipt['new_physical_trials'])
