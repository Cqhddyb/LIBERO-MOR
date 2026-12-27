"""Verify both audited model observers and compare with non-visual controls. No inference."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import exam153 as x
from exam153 import f,encode,sha,need,skill,tree
import vla_diag_rua_terminal as terminal

HERE = f.HERE
PILOT = dict(zip(f.MODELS,('c6c1bcad66054c9171fb58c691b51e3fe7cdbb6286f2c0d0f384ecfcb90a5a5c',
                           '39f04cd4b05b8230557442dcb655f4c0d7a901d4df548db3d659d06355a459ca'),strict=True))
REST = 'bf8f7f7867c3b678cb54b0397e8c14f6ab05dac81b6c7327df2e9be6f28a6d52'
DEMO = '9cf230c0176d99fce4a32bf2ed648019b9e3cdd7cdca5b5e7f62ece6c055f6ce'


def join(name,remaining,images=None):
    first = skill.read(HERE/f'pilot-{name}.json',PILOT[name])
    gate = x.verify(name,'pilot',first,images)
    need(x.verify(name,'rest',remaining,images)==gate,'unstable warm control')
    calls = first['calls']+remaining['calls']
    replies = first['receipts']+remaining['receipts']
    answers = {r['question']:r['answer'] for r in calls}
    need(len(answers)==len(calls)==324,'repeated response')
    spec = terminal.roster()
    need(len({r['packet'] for r in calls})==324 and set(answers)==set(spec['inputs']),'packet overlap')
    result = terminal.score(terminal.transcript(answers))
    cost = dict(calls=len(calls),input_tokens=sum(c['input_tokens'] for c in calls),
                output_tokens=sum(c['tokens'] for c in calls),model_ns=sum(c['local_ns'] for c in calls),
                host_wait_ns=sum(r['wait_ns'] for r in replies))
    return dict(snapshot=first['gate']['profile']['model'],pilot=PILOT[name],
                rest=sha(encode(remaining)+b'\n'),cost=cost,card=result)


def build(rest,images=None):
    need(set(rest)==set(f.MODELS) and sha(encode(rest)+b'\n')==REST,'changed remainder')
    controls = {word:terminal.score(terminal.constant(word)) for word in ('DONE','FAILED')}
    need(sha(encode(controls['FAILED'])+b'\n')==DEMO,'constant CLI mismatch')
    outcomes = {m:join(m,rest[m],images) for m in f.MODELS}
    need(len({v['snapshot'] for v in outcomes.values()})==2,'substituted checkpoint')
    return dict(schema='terminal-cross-audit-v1',inputs=x.PIN,logs=REST,controls=controls,models=outcomes,
                new_model_calls=sum(v['cost']['calls'] for v in outcomes.values()),new_physical_trials=0)


def check(archive=None):
    raw = gzip.decompress((HERE/'remaining.json.gz').read_bytes())
    doc = json.loads(raw,object_pairs_hook=tree.strict_object)
    need(raw==encode(doc)+b'\n','noncanonical model evidence')
    card = build(doc,None if archive is None else tree.read_images(f.e.bank(),archive))
    need(encode(card)+b'\n'==skill.raw(HERE/'card.json'),'changed terminal card')
    return card


def display(card):
    for name,v in card['models'].items():
        print('153 | isolated terminal checks, not robot trials |',name,end=' | ')
        terminal.display(v['card'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    a = ap.parse_args()
    card = check(a.archive)
    print(sha(encode(card)+b'\n'))
    display(card)
