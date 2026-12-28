"""Read sealed responses first; join the previously measured branches by parent motion digest."""
import argparse
import json

import actions235 as decisions
from actions235 import HERE, encode, need, pin, read, save, score
import compare200 as reference

ANSWERS = 'e8ad6a97a220568df97b5f25d3d1ca2965b65bf73213744447665633807f8bc1'


SEALED = {'2b':ANSWERS,
          '8b':'98a5839261b5468fef53c130abfc7bc46505d882893d7115e1152aaf3adf4b7e'}


def check(write=False,model='2b'):
    need(model in SEALED,'choice ledger has not been sealed')
    ledger = decisions.check(model)
    need(pin(ledger)==SEALED[model] and ledger['worker']==model, 'different six-order decisions')
    physical = reference.physical.check()
    need(pin(physical)==reference.PHYSICAL and not physical['pending'] and physical['excluded_returns']==[42,43]
         and physical['full_48_score'] is None, 'different forks or exclusions')
    panel = physical['paired']
    counts = score.project(panel['by_return'],ledger['actions']['decisions'])
    prior = read(decisions.previous.HERE/'card.json')['panels']['all']
    for n,name in enumerate(reference.ORDER):
        m = counts['per_menu'][score.NAMES[n]]
        for metric in score.forks.METRICS:
            old = prior[name][model]['overall'][metric]
            need((m[metric],m['calls'])==(old['successes'],old['skill_calls']), 'old projection drift')
    need(counts['returns']==46 and panel['starts']==22 and all(row is None or row['changed']==
         ledger['actions']['real']['swaps'][k]['changed'] for k,row in counts['swaps'].items()), 'bad join')
    card = dict(schema='rua-measured-menu-contrast-v1',decisions=SEALED[model],physical=reference.PHYSICAL,
                worker=model,pairs=23,starts=panel['starts'],conditional=counts,full_48_score=None)
    path = HERE/f'{model}-card.json'
    if write:
        save(path,card)
    need(encode(card)==encode(read(path)),'changed conditional results')
    return card


def display(doc):
    label = '8B ' if doc['worker']=='8b' else ''
    print(f'235 | {label}six tool orders at 46 hand-backs, conditional only |',pin(doc))
    print(json.dumps(doc['conditional'],sort_keys=True))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--write',action='store_true')
    p.add_argument('--model',choices=decisions.MODELS,default='2b')
    display(check(**vars(p.parse_args())))
