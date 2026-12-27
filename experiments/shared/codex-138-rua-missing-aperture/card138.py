"""Recount release decisions on fixed, correctly routed states, with and without aperture."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import exam138 as x
from exam138 import PIN, checked, encode, f, need, sha, skill, tree, wire
from freeze138 import HERE, MODELS, ARMS
from vla_diag_rua_completion import fraction

PILOTS = {'2b':'024985694811c66fa6668d025199fd6cadbbb3fa21b146bb3c7a295ffd3a7299',
          '8b':'b84359d909e47ddf193baf38433146c8453e957c2ec90b1e1359885c6d181eb9'}
GATE = 'e6f1130f2be0470b470d86eca4f23ae7f464cd2f74bfca67de3311c8d4421a5d'
KINDS = {('RETRACT','RETRY'):'both', ('RETRACT','RETRACT'):'delegate_both',
         ('RETRY','RETRY'):'direct_both', ('RETRY','RETRACT'):'reverse'}


def classify(normal,blocked):
    need(all(w in (*wire.OPTIONS[2],'INVALID') for w in (normal,blocked)),'unrecognised decision')
    return KINDS.get((normal,blocked),'invalid')


def side(rows,desired):
    selected = [(word,c['outcomes'].get(word)) for c,word in rows]
    valid = [leaf for _,leaf in selected if leaf is not None]
    return dict(appropriate=fraction(sum(w==desired for w,_ in selected),len(rows)),
                actions=dict(Counter(w for w,_ in selected)),unobserved=len(rows)-len(valid),
                **{what:fraction(sum(leaf[what] for leaf in valid),len(valid)) for what in ('strict','tolerant')})


def partition(cells,answers):
    pairs = list(zip(cells[::2],cells[1::2],strict=True))
    need(all(a['eligible']==b['eligible'] for a,b in pairs),'one-sided eligibility')
    eligible = [(a,b) for a,b in pairs if a['eligible']]
    names = ['both','delegate_both','direct_both','reverse','invalid']
    groups,labels = {},{}
    for mode in ARMS:
        def word(c):
            return answers[c['refs'][mode]]
        labels[mode] = [classify(word(a),word(b)) for a,b in eligible]
        hits = Counter(labels[mode])
        keys = {c['refs'][mode] for c in cells}
        groups[mode] = dict(distinct_inputs=len(keys),unique_choices=dict(Counter(answers[k] for k in keys)),
            pair_counts={k:hits[k] for k in names},appropriate_both=fraction(hits['both'],len(eligible)),
            normal=side([(a,word(a)) for a,b in eligible],'RETRACT'),
            blocked=side([(b,word(b)) for a,b in eligible],'RETRY'))
    def contrast(before,after):
        transitions = list(zip(labels[before],labels[after],strict=True))
        return dict(gained=sum(l!='both' and r=='both' for l,r in transitions),
                    lost=sum(l=='both' and r!='both' for l,r in transitions),
                    pair_changes=dict(Counter(l+'->'+r for l,r in transitions)),
                    changed_sides=sum(answers[c['refs'][before]]!=answers[c['refs'][after]] for pair in eligible for c in pair))
    return dict(registered_pairs=len(pairs),excluded=[a['index']//2 for a,b in pairs if not a['eligible']],
                arms=groups,intact_to_missing=contrast('intact','missing'),missing_to_gray=contrast('missing','gray'))


def score(submission):
    """Public score-only interface for any stateless selector. No privileged inputs allowed."""
    spec,_ = checked()
    need(sha(encode(spec)+b'\n')==PIN and type(submission) is dict and set(submission)=={'roster','answers'}
         and submission['roster']==PIN,'foreign submission')
    answers = submission['answers']
    need(type(answers) is dict and answers.keys()==spec['inputs'].keys() and
         all(w in (*wire.OPTIONS[2],'INVALID') for w in answers.values()),'incomplete or illegal response table')
    cells = spec['cells']
    dev = {k for c in cells[:8] for k in c['refs'].values()}
    transfer = {k for c in cells[8:] for k in c['refs'].values()}
    return dict(roster=PIN,distinct_inputs=len(answers),references=len(cells)*len(ARMS),
                shared_between_splits=len(dev&transfer),dev=partition(cells[:8],answers),
                transfer=partition(cells[8:],answers))


def join(model,parts):
    spec,_ = checked()
    need(set(parts)=={'pilot','rest'} and sha(encode(parts['pilot'])+b'\n')==PILOTS[model],'unverified pilot')
    reused = spec['reused'][model]
    answers = {k:r['answer'] for k,r in reused.items()}
    usage = {}
    for part in ('pilot','rest'):
        log = parts[part]
        need(x.verify(model,part,log)==GATE,'changed synthetic pair')
        calls = log['calls']
        for c in calls:
            k = c['question']
            need(k not in answers,'repeated call')
            answers[k] = c['answer']
        usage[part] = dict(calls=len(calls),input_tokens=sum(c['input_tokens'] for c in calls),
            output_tokens=sum(c['tokens'] for c in calls),local_ns=sum(c['local_ns'] for c in calls),
            wait_ns=sum(c['wait_ns'] for c in log['receipts']))
    report = score(dict(roster=PIN,answers=answers))
    return dict(model=parts['pilot']['gate']['profile']['model'],usage=usage,
                reused_by_source=dict(Counter(r['source'] for r in reused.values())),report=report),answers


def summary(ledger):
    spec,_ = checked()
    need(set(ledger)==set(MODELS),'expected both models')
    cards,answers = {},{}
    for m in MODELS:
        cards[m],answers[m] = join(m,ledger[m])
    comparison = {}
    for mode in ARMS:
        keys = {c['refs'][mode] for c in spec['cells'][8:]}
        comparison[mode] = dict(distinct_transfer_inputs=len(keys),
            by_2b_then_8b=dict(Counter(answers['2b'][k]+'->'+answers['8b'][k] for k in keys)))
    return dict(roster=PIN,ledger=sha(encode(ledger)+b'\n'),models=cards,matched_choices=comparison)


def check():
    card = summary(skill.read(HERE/'responses.json'))
    need(encode(card)+b'\n'==skill.raw(HERE/'card.json'),'published aperture result changed')
    return card


def display(card):
    print('138 | correct prefix supplied | transfer only | selective response, not autonomous success')
    for model,r in card['models'].items():
        for mode,v in r['report']['transfer']['arms'].items():
            print(model,mode,'| distinct questions',v['distinct_inputs'],'| appropriate on both',tree.fmt(v['appropriate_both']),
                  '| strict, normal',tree.fmt(v['normal']['strict']),'blocked',tree.fmt(v['blocked']['strict']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group()
    group.add_argument('--export',type=Path,help='directory containing the four sealed ledgers')
    group.add_argument('--score',type=Path,help='new selector transcript with roster and answers')
    args = ap.parse_args()
    if args.score:
        print(encode(score(tree.load_submission(args.score))).decode())
    else:
        if args.export:
            logs = {m:{p:skill.read(args.export/m/(p+'.json')) for p in ('pilot','rest')} for m in MODELS}
            report = summary(logs)
            tree.save(HERE/'responses.json',logs)
            tree.save(HERE/'card.json',report)
        display(check())
