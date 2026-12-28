"""Check live decisions and measured continuations before charging the final 40 ticks."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-179-rua-tray-recoverability'))
import card179 as source
from card179 import encode, need, sha, skill
import vla_diag_rua_takeover_budget as budget

PIN = '029c97efa57e5a26fb93d89c0f1424a03336a05e300aec44069fd01e19ffe060'


def build():
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/'validated'
        prior = source.recount(folder=folder)
        need(sha(encode(prior)+b'\n')==PIN,'different release evidence')
        docs = {k:json.loads((folder/(k+'.json')).read_bytes(),object_pairs_hook=budget.unique)
                for k in ('development','transfer')}
    need(set(docs['development']['registered']).isdisjoint(docs['transfer']['registered']),'split leakage')
    out = dict(source=PIN,policy_calls=0,new_physical_trials=0,results={})
    for name,doc in docs.items():
        costs = prior[name]['costs']
        data = budget.evaluate(doc)
        group = data['scheduled']
        need(costs['ticks_per_choice']==data['final_ticks_per_request'] and
             group['direct_ticks']==costs['direct_ticks_by_request']['observed'] and
             group['requests']*20==costs['direct_ticks_by_request']['always_direct'] and
             group['requests']==prior[name]['counts']['requests'],'cost mismatch')
        out['results'][name] = dict(inputs=sha(encode(doc)),summary=data)
    return out,docs


def check(write=False,export=None):
    card,docs = build()
    if write:
        source.run.live.save(HERE/'card.json',card)
    need(encode(card)==encode(skill.read(HERE/'card.json')),'changed allocation card')
    if export:
        export.mkdir()
        for name,doc in docs.items():
            source.run.live.save(export/(name+'.json'),doc)
    return card


def display(card):
    for split,record in card['results'].items():
        group = record['summary']['scheduled']
        metrics = group['events']['strict']
        swap = metrics['fixed_by_pair']
        exact = swap['uniform']
        print('186 |',split,'| direct ticks',group['direct_ticks'],'| observed strict',metrics['observed'],
              'of',group['requests'],'| swapped',swap['swap_all'],'| equal side expectation',
              exact['numerator']/exact['denominator'],'| measured branches, not new trials')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    args = ap.parse_args()
    display(check(args.write,args.export))
