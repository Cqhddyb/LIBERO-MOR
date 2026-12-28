"""Apply precommitted decisions to independently measured outcomes. Not a live rollout."""
import argparse
from pathlib import Path
import sys

import actions198 as actions
from actions198 import HERE, encode, need, read, save, sha
sys.path.insert(0,str(HERE.parent/'codex-197-rua-reoffer-at-return'))
import screened197 as physical
from screened197 import card, value

ACTIONS = '6324240a05229c12ce2935508d2fb1091735e4b89f4b0cbe471d89c705432516'
EVIDENCE = 'c180bde42501781df30e3cef7e4a68a86422375d0b5c537fa03229321f024358'


def compare(out,explicit,rule):
    need(out.keys()==explicit.keys()==rule.keys(),'different return inventories')
    if 'invalid' in explicit.values():
        return None
    new = value.score(out,explicit)
    old = value.score(out,rule)
    metrics = {}
    for metric in value.METRICS:
        x,y = new[metric],old[metric]
        a,b = x['projection'],y['projection']
        paired = [(v[explicit[k]][metric],v[rule[k]][metric]) for k,v in out.items()]
        gain = sum(i and not j for i,j in paired)
        harm = sum(j and not i for i,j in paired)
        need(a['successes']-b['successes']==gain-harm,'unmatched results')
        metrics[metric] = dict(explicit=a,acceptance=b,explicit_only=gain,acceptance_only=harm,
                 decisive=x['only_hold']+x['only_retry'],correct=a['gains']+x['only_hold']-a['costs'],
                 both_work=x['both'],neither_works=x['neither'])
    return dict(n=len(out),changed=sum(explicit[k]!=rule[k] for k in out),**metrics)


def match(x,measured):
    need(sha(encode(x))==ACTIONS and sha(encode(measured))==EVIDENCE and measured['full_score'] is None
         and measured['omitted_slots']==[84,85,86,87],'wrong decision source, physical evidence or exclusions')
    observed = x['actions']['decisions']
    projected = card.choices()
    groups = card.groups()
    allowed = set(groups['all'])
    out = measured['sensitivity']['by_return']
    need(set(out)<allowed and all(v.keys()==allowed for v in (*observed.values(),*projected.values())),
         'decision inventory drift')
    scores = {}
    for a,b in (('hold_first','accept_first'),('retry_first','reject_first')):
        explicit,rule = observed[a],projected[b]
        diffs = sum(explicit[k]!=rule[k] for k in allowed)
        entry = dict(reference=b,changed_on_all_returns=diffs,sensitivity=None)
        if 'invalid' not in explicit.values():
            entry['sensitivity'] = {}
            for name,ids in groups.items():
                keys = set(ids)&out.keys()
                def select(m):
                    return {k:m[k] for k in keys}
                row = compare(select(out),select(explicit),select(rule))
                need(all(row[m]['acceptance']==measured['sensitivity']['scores'][name]['by_menu'][b][m]
                         for m in value.METRICS),'fixed mapping changed')
                entry['sensitivity'][name] = row
        scores[a] = entry
    # Pair the exact same states, rather than comparing only the marginal totals.
    contrast = None
    if all(v['sensitivity'] is not None for v in scores.values()):
        left,right = observed['hold_first'],observed['retry_first']
        contrast = dict(changed_action=sum(left[k]!=right[k] for k in out),
                        extra_skill_calls=28*sum(int(right[k]=='retry')-int(left[k]=='retry') for k in out))
        for metric in value.METRICS:
            pairs = [(v[left[k]][metric],v[right[k]][metric]) for k,v in out.items()]
            contrast[metric] = dict(both=sum(a and b for a,b in pairs),hold_first_only=sum(a and not b for a,b in pairs),
                                    retry_first_only=sum(b and not a for a,b in pairs),neither=sum(not (a or b) for a,b in pairs))
    return dict(schema='rua-reoffer-action-comparison-v1',decisions=ACTIONS,branches=EVIDENCE,
                physical_full_score=None,observed_returns=len(allowed),sensitivity_returns=len(out),
                withheld_pair=measured['omitted_pair'],new_physical_trials=0,menus=scores,menu_contrast=contrast)


def check(write=False,export=None):
    a,b = actions.check(),physical.check()
    doc = match(a,b)
    if write:
        save(HERE/'comparison.json',doc)
    need(encode(read(HERE/'comparison.json'))==encode(doc),'decision projection drift')
    if export is not None:
        physical.check(export=export)
        for menu,m in a['actions']['decisions'].items():
            if doc['menus'][menu]['sensitivity'] is not None:
                save(export/(menu+'.json'),{k:m[k] for k in b['sensitivity']['by_return']})
    return doc


def display(doc):
    print('198 | measured forks, conditional decisions, no full physical score | paired returns',doc['sensitivity_returns'])
    for name,x in doc['menus'].items():
        if x['sensitivity'] is None:
            print(name,'| unresolved action, no projection')
            continue
        v = x['sensitivity']['all']['strict']
        print(name,'| explicit / fixed acceptance strict',v['explicit']['successes'],v['acceptance']['successes'],
              '| decisive correct',v['correct'],'of',v['decisive'],'| neither works',v['neither_works'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--export',type=Path)
    doc = check(**vars(ap.parse_args()))
    print(sha(encode(doc)))
    display(doc)
