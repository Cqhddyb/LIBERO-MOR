"""Compile the released forward folds without exposing any test outcome to the dispatcher."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PAST = HERE.parent/'codex-250-rua-target-transfer'
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_skill_choice as api
from vla_diag_rua_skill_choice import coverage, digest, encode, need, read, transfer

P = '7ffe8f43d116769fa320e70808da8740a6caa631ac6d5400e048607192b5891f'
E = '2560ab927c70994bc97cf3b519bae98f5235c50807732867725fa93184b3a1d2'


def save(path, content):
    with path.open('xb') as f:
        f.write(encode(content)+b'\n')


def source_only():
    plan = read(PAST/'plan.json')
    ledger = read(PAST/'outcomes.json.gz')
    need(digest(ledger) == E and ledger['plan'] == digest(plan) == P, 'unbound parent')
    keys = set().union(*(transfer.source_keys(route,0) for route in plan['routes']))
    need(len(keys) == 496, 'wrong source key set')
    return {key:ledger['outcomes'][key]['strict'] for key in sorted(keys)}


def compile_plan():
    plan = read(PAST/'plan.json')
    source = read(HERE/'source.json')
    need(encode(source) == encode(source_only()), 'not the forward source labels')
    doc, texts = api.schedule(plan,P,source)
    counts = coverage(doc)
    need(counts['logical'] == 1488 and counts['test_requests'] == 248 and
         all(len(api.packet(t)) <= 1600 for t in texts.values()), 'unexpected payload')
    return doc,texts


def frozen():
    manifest, texts = compile_plan()
    need(encode(read(HERE/'schedule.json')) == encode(manifest),'changed schedule')
    return manifest, texts


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    if ap.parse_args().freeze:
        save(HERE/'source.json',source_only())
        save(HERE/'schedule.json',compile_plan()[0])
    doc, texts = frozen()
    print('source',doc['source'],'schedule',digest(doc),coverage(doc))
