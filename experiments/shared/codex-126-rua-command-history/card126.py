"""Recount the image / requested goal / displayed tool-log contrasts and shortcut controls."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from exam126 import HERE, PANEL, base, encode, locked, need, old, sha, verify
from score126 import controls, score, source

PILOT = 'ff4fcedf5f4d97be73947c9030eaa735f320d29c025f29810430493519599c24'
FIRST = '4c932f2303657e2d07b66f0fb8a7123b840b19fe5e069b51be5cba351ca8ab93'
LEDGER = '2f663f7c2ebc91135272ad0848e91da47aeec9b97ad801b047a3fa3b20d4f091'


def build(spec,doc):
    need(verify(spec,doc,72)==PILOT, 'wrong first four responses')
    initial = doc['records'][:4]
    first = initial[0]['gate']
    keys = [r['gate'] for r in doc['records']]
    need(first!=keys[-1] and keys==[first]*4+[keys[-1]]*68, 'unexpected worker session')
    block = dict(records=initial,gates={first:doc['gates'][first]})
    need(sha(encode(block)+b'\n')==FIRST and sha(encode(doc)+b'\n')==LEDGER,'modified results')
    choices = [r['reply'] for r in doc['records']]
    measurement = score(spec,[r['button'] for r in choices])
    cost = dict(fresh=len(choices),input_tokens=sum(r['input_tokens'] for r in choices),
                generated_tokens=sum(r['tokens'] for r in choices),
                prompt_lengths=dict(Counter(str(r['input_tokens']) for r in choices)),
                total_worker_ms=round(sum(r['ms'] for r in choices),3))
    return dict(panel=PANEL,policy=base.PINS['8b'],ledger=LEDGER,model=measurement,controls=controls(spec),
                cost=cost,physical_states=len(spec['states']),new_policy_episodes=0,network_incidents_measured=False)


def check(folder=None):
    spec = locked()
    path = HERE/'8b.json'
    if folder is not None:
        doc = base.load(folder,72)
        card = build(spec,doc)
        old.write(path,doc)
        old.write(HERE/'card.json',card)
    doc = source.rebuilt.r.pinned(path,LEDGER)
    card = build(spec,doc)
    need(encode(card)+b'\n'==(HERE/'card.json').read_bytes().replace(b'\r\n',b'\n'),'published history card changed')
    return card


def display(card):
    r = card['model']
    print('126 | 8B | command-history pairs',r['history_pairs'],
          '| images both right / 12 at fixed text', {k:v['both_correct'] for k,v in r['fixed_text_image'].items()})
    for name,d in r['tracks'].items():
        print(name,'| correct',d['single']['n'],'/24 | actions',d['actions'],'| both intentions',
              d['same_image_switch_instruction']['both_correct'],'/12 | both orders',d['swap_option_order']['both_correct'],
              '/12 | all eight',d['all_eight']['n'],'/3')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export',type=Path)
    display(check(p.parse_args().export))
