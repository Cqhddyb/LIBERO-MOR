"""Check both completed phases and export a selection without joining a single test outcome."""
import argparse
import gzip
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import exam251 as e
import host251 as host
from exam251 import HERE, api, digest, encode, need, read, save
import vla_diag_rua_skill_card as grading

MODEL = 'f292295f527bc31ca5a6103218139ab3093d5eb169a113abfaf369903c4fccc1'
SCHEDULE = '88be347994a38926099430a8f16d3c8eb7a5d9c3ab0ba5883e5ccca95b5ebdaf'
GATE = '5cc1ec6f304921b35dc2068f3772576281d1d3c84ba0ef567b72b7843ba4935f'
PILOT = 'cc0a4f445a1e81bdd2114ef2ca57d6e27b88681d23c96ce2a747a2e7f4c864df'


def verified(rest_pin):
    manifest, texts = e.frozen()
    need(digest(manifest) == SCHEDULE and digest(host.worker.profile()) == MODEL, 'changed worker or scheduling')
    need(host.verify(read(HERE/'gate.json'),[],GATE) == '63870ec11cf1e1946181fde64c00727f760ce580ccbe8a9e0c942deac6c1828e',
         'unexpected synthetic session')
    records, tokens = [], set()
    for phase, filename, expected in [('pilot','pilot.json',PILOT), ('rest','rest.json.gz',rest_pin)]:
        completed = read(HERE/filename)
        need(host.verify(completed,manifest[phase],GATE) == expected, 'changed phase')
        for record in completed['calls']:
            w = record['worker']
            key = w['question']
            need(host.worker.unpack(api.packet(texts[key])) == texts[key] and w['token_digest'] not in tokens,
                 'unmatched or aliased token stream')
            tokens.add(w['token_digest'])
            records.append(dict(question=key, logits=w['logits'], local_ns=w['local_ns'], wait_ns=record['wait_ns']))
    need(len(tokens) == len(texts) == 1366, 'wrong question count')
    evidence = dict(schema=grading.SCHEMA, worker=MODEL, schedule=SCHEDULE, calls=records)
    selected = grading.freeze(manifest,SCHEDULE,MODEL,evidence)
    return evidence, selected


def publish(rest_pin, write=False):
    evidence, selected = verified(rest_pin)
    raw, frozen = HERE/'answers.json.gz', HERE/'selection.json'
    if write:
        need(not raw.exists() and not frozen.exists(), 'already published')
        with raw.open('xb') as f:
            f.write(gzip.compress(encode(evidence)+b'\n',mtime=0))
        save(frozen, selected)
    need(encode(read(raw)) == encode(evidence) and encode(read(frozen)) == encode(selected),'selection mismatch')
    return dict(answers=digest(evidence), selection=digest(selected), cost=selected['cost'], score=None)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rest',required=True)
    ap.add_argument('--write',action='store_true')
    args = ap.parse_args()
    print(publish(args.rest,args.write))
