"""Map separately sealed supervisor choices to measured physical consequences. Not an online run."""
import argparse
from collections import Counter
from pathlib import Path
import sys

import actions200 as actions
from actions200 import HERE, encode, need, read, save, sha
sys.path.insert(0,str(HERE.parent/'codex-199-rua-crossover-retry'))
import card199 as physical
from card199 import api

ANSWERS = 'bc5534592cc3964cf469bbadc8a3f87544af8ca267b65bbc3fdc5793f7613707'
PHYSICAL = '78278b95b41f31f9c3a84060032fbaa5c51774cdd2974904e3bddc1c62cf0c06'
ORDER = ('hold_first','same_first','switch_first')


def contrast(out,choices):
    need(set(choices)==set(ORDER) and all(m.keys()==out.keys() for m in choices.values()),'different inventories')
    if any('invalid' in m.values() for m in choices.values()):
        return None
    selected = {}
    for k,r in out.items():
        words = [choices[name][k] for name in ORDER]
        need(all(word in api.RELATIVE for word in words),'unknown decision')
        selected[k] = [api.resolve(r,word) for word in words]
    changed = sum(len(set(v))>1 for v in selected.values())
    result = dict(returns=len(out),different_choice=changed)
    for metric in api.METRICS:
        cells = Counter(''.join('1' if out[k][arm][metric] else '0' for arm in arms) for k,arms in selected.items())
        changed_result = len(out)-cells['000']-cells['111']
        need(changed_result<=changed,'decision-invariant outcome changed')
        result[metric] = dict(by_menu_order={f'{i:03b}':cells[f'{i:03b}'] for i in range(8)},
                              different_outcome=changed_result,changed_choice_only=changed-changed_result)
    return result


def match(observed,measured):
    need(sha(encode(observed))==ANSWERS and sha(encode(measured))==PHYSICAL and not measured['pending'] and
         measured['full_48_score'] is None and measured['excluded_returns']==[42,43],'unbound panel')
    matched = measured['paired']
    out = matched['by_return']
    choices = observed['actions']['decisions']
    diffs = contrast(out,choices)
    projected = {}
    for menu,m in choices.items():
        if 'invalid' in m.values():
            projected[menu] = None
            continue
        scores = physical.score(out,m)
        projected[menu] = {}
        for name,row in scores.items():
            projected[menu][name] = {}
            for metric in api.METRICS:
                selected = row[metric]['policies'].pop('selected')
                projected[menu][name][metric] = selected
            need(row==matched['scores'][name],'changed baseline or denominator')
    return dict(schema='rua-delegation-conditional-v1',actions=ANSWERS,physical=PHYSICAL,full_48_score=None,
                new_physical_trials=0,returns=len(out),order=list(ORDER),menus=projected,contrast=diffs)


def check(write=False,export=None):
    a = actions.check()
    b = physical.check()
    report = match(a,b)
    if write:
        save(HERE/'comparison.json',report)
    need(encode(report)==encode(read(HERE/'comparison.json')),'different projection')
    if export is not None:
        physical.check(export=export)
        for menu,m in a['actions']['decisions'].items():
            if report['menus'][menu] is not None:
                save(export/(menu+'.json'),m)
    return report


def display(doc):
    print('200 | same measured states, conditional action projections only | returns',doc['returns'])
    for menu in ORDER:
        item = doc['menus'][menu]
        if item is None:
            print(menu,'unresolved action; no projection')
            continue
        s = item['all']['strict']
        print(menu,'strict',s['successes'],'| gains / losses',s['gains'],s['losses'],
              '| on disagreements',s['on_disagreements'],'| selected skill queries',s['skill_calls'])
    if doc['contrast'] is not None:
        print('changed decisions',doc['contrast']['different_choice'],
              '| changed strict outcomes',doc['contrast']['strict']['different_outcome'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    report = check(**vars(ap.parse_args()))
    print(sha(encode(report)))
    display(report)
