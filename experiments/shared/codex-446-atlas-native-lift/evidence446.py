"""Verify the original block table BEFORE deriving the compact offline 446 input.

The stored replay receipt is never edited. The compact checksum used inside
native446.grade is derived, not a second replay or a replacement receipt.
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import pilot446 as pilot
from pilot446 import a, run, need, digest, read, save, source, canonical, sha

ARCHIVED = '6e107178193e64dc3f06345104aca94c579faf0a039b3dde3f569e70742f7e29'


def compact(u):
    need(set(u) == {'motion','first','blocks','stats','replay','commitments'}, 'missing raw commitments')
    m, blocks, v = u['motion'], u['commitments'], u['replay']
    need(type(blocks) is list and len(blocks) == 28 and digest(blocks) == u['blocks'] and
         all(set(b) == {'applied','axes','grip','state','contacts'} and all(map(a.valid,b.values())) for b in blocks)
         and [b['applied'] for b in blocks] == m['delivered'], 'unbound block table')
    need(set(v) == {'replayed','attested','replay_ns'} and v['replayed'] == digest(m) and
         v['attested'] == digest([digest(m),blocks]), 'original replay mismatch')
    old = {k:x for k,x in u.items() if k != 'commitments'}
    # The v1 grader expects a checksum over two digests rather than the full table.
    # Derive only in memory after checking BOTH links against the full, unedited replay.
    return dict(old, replay=dict(v,attested=digest([v['replayed'],digest(blocks)])))


def archival(u):
    need(digest({k:x for k,x in u.items() if k != 'commitments'}) == ARCHIVED, 'changed original Molmo role 1')
    compact(u)
    return u


def convert(model, doc):
    if model == 'molmo':
        archival(doc['units'][0])
    return dict(doc, units=[compact(u) for u in doc['units']])


def assess(data, model, phase, doc):
    return pilot.assess(data,model,phase,convert(model,doc))


def card(data):
    return pilot.card(data,lambda m,p:convert(m,a.opened(m,p)))


def inspect(folder, s, j, h):
    u = run.inspect(folder,s,j,h)
    blocks = read(folder/'measured.json')['blocks']
    tape = (folder/'applied.bin').read_bytes()
    for i, b in enumerate(blocks):
        start = i*run.STRIDE*28
        part = tape[start:start+run.STRIDE*28]
        need(sha(b''.join(part[t:t+24] for t in range(0,len(part),28))) == b['axes'] and
             sha(b''.join(part[t+24:t+28] for t in range(0,len(part),28))) == b['grip'], 'axis or grip changed')
    bound = dict(u,commitments=blocks)
    a.grade(s,j,h,compact(bound))
    return bound


def original(data,store):
    pilot.original(data,store)
    j = pilot.remaining(data[1],'molmo')[0]
    return archival(inspect(store/j['key'],data[0]['starts'][0],j,10))


def remaining(plan, model):
    return pilot.remaining(plan,model)[int(model=='molmo'):]


def fresh(data,model,phase,store):
    need(phase == 'pilot' and store.resolve(strict=True) == store and store.is_dir() and
         not store.is_relative_to(a.ROOT), 'wrong scope')
    original(data,store)
    for j in remaining(data[1],model):
        folder = store/j['key']
        need(not folder.is_symlink() and not folder.exists(), 'reserved or attempted')


def check(data,model,phase,store):
    prior = pilot.original(data,store)
    units = [inspect(store[j['key']],data[0]['starts'][0],j,data[1]['profiles'][model]['horizon'])
             for j in pilot.remaining(data[1],model)]
    doc = dict(plan=pilot.PIN,model=model,phase=phase,interrupted=prior if model=='molmo' else None,units=units)
    assess(data,model,phase,doc)
    return doc


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--expect')
    args = cli.parse_args()
    result = card(a.design())
    need(not args.expect or digest(result) == args.expect,'changed card')
    print(canonical(result))
    print(digest(result))
