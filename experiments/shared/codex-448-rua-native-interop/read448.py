"""Audit the public linkage and recount disclosed counters. Never open private packets here."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'codex-446-atlas-native-lift'
sys.path[:0] = [str(PREV),str(HERE)]
import first446 as old
from first446 import need, digest, canonical
from native446 import valid, source, read, save, ROOT

VERSION = 'native-rua-interop-v1'
GROUPS = dict(xyz=3, rotation=3, gripper=1)


def sealed():
    doc = json.loads(gzip.decompress(old.FILE.read_bytes()))
    need(digest(old.recount(old.a.design(),doc)) == 'd84e553e5e2a9d55779bd4f69b04b000ba8c27dd57fe3fcf2e2392a454ac1633',
         'wrong source evidence')
    return doc['verified']


def scripts():
    pins = [HERE/'private448.py',HERE/'read448.py']+[ROOT/'scripts'/f'vla_diag_{n}.py' for n in
             ('rua_native_codec','rua_open_control','pair_runtime','rua_hybrid','rua_native_window')]
    return digest([source(p) for p in pins])


def check(doc):
    u = sealed()
    need(set(doc)=={'schema','source','implementation','rows','cache','actions'} and doc['schema']==VERSION and
         doc['source']==old.SEAL and doc['implementation']==scripts() and
         doc['cache']==dict(requests=112,captures=56,hits=56) and
         doc['actions']==u['motion']['commands']==u['stats']['proposed'], 'incorrect provenance or cache')
    wrong = Counter()
    losses = {k:Counter() for k in GROUPS}
    count = 0
    for i,(b,q,receipt) in enumerate(zip(doc['rows'],u['stats']['queries'],u['commitments'],strict=True)):
        need(set(b)=={'t','packet','typed','returned','wire','reuse','continuous','quantized','omission','loss','ticks'} and
             b['t']==q['t']==i*10 and b['packet']==q['packet'] and b['continuous']==q['native']==receipt['applied'] and
             b['wire']==b['reuse'] and b['typed']==b['returned'] and
             all(valid(b[k]) for k in ('wire','typed','quantized')), 'unlinked packet or changed response')
        need(set(b['omission'])=={'front','wrist'} and all(type(x) is bool for x in b['omission'].values()),
             'bad view negative control')
        wrong.update(b['omission'])
        need(set(b['loss'])==set(GROUPS),'incomplete actions')
        changed = []
        for name, width in GROUPS.items():
            c = b['loss'][name]
            need(set(c)=={'ticks','values'} and all(type(x) is int for x in c.values()) and
                 0<=c['ticks']<=10 and c['ticks']<=c['values']<=width*c['ticks'], 'invalid component count')
            changed.append(c['ticks'])
            losses[name].update(c)
        need(type(b['ticks']) is int and max(changed)<=b['ticks']<=min(10,sum(changed)) and
             (not b['ticks'] or b['continuous']!=b['quantized']), 'invalid row union')
        count += b['ticks']
    need(len(doc['rows'])==28, 'missing packets')
    return dict(schema=VERSION,ledger=digest(doc),source=old.SEAL,existing_traces=1,new_trials=0,
                typed_roundtrips=28,continuous_ticks=280,cache=doc['cache'],omitted_flip_mismatches=dict(wrong),
                ternary_changed_ticks=count,ternary_changed_values=sum(c['values'] for c in losses.values()),
                ternary_by_channel={k:dict(c,of_values=280*GROUPS[k]) for k,c in losses.items()})


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--expect')
    args = cli.parse_args()
    result = check(read(HERE/'ledger.json'))
    need(not args.expect or args.expect==digest(result),'changed summary')
    print(canonical(result))
    print(digest(result))
