"""Offline linkage only. Reuse each distinct answer across its matching physical requests."""
from __future__ import annotations

from itertools import product

import card217 as card
from card217 import api, physical, need, pin

PILOT = 'd214e9fd20c53f0a933607a86153af5c19470ac5535aadfe5235d72cea8a2e11'
REST = 'e4043515f1373526abbc1b240b3292eab44d8ccb1a5d877abf15fba91fcd88fb'
FULL = '941e60a99537a231d8577a787b54fa713f8ff73fa3255ec2abaaffce4b16741f'


def lookup(row, earlier, intent, selected):
    """Use the intended goal's judge, not the judge of the selected action."""
    need(intent in api.INTENTS and (selected in api.INTENTS or selected is None),'unregistered choice')
    offered = intent=='keep' or row['opportunity']
    result = dict(offered=offered,earlier=earlier,legal=selected is not None,
                  correct=selected==intent,strict=None,injected=None)
    if offered and selected is not None:
        chosen = 'keep' if selected=='keep' else 'flush'
        criterion = intent+'_strict'
        result['strict'] = row[chosen][criterion]
        need(type(result['strict']) is bool,'missing eligible endpoint')
        if intent=='stop':
            # An unchanged continue decision is the same physical branch in both comparisons.
            result['injected'] = row['drain' if selected=='stop' else 'keep'][criterion]
            need(type(result['injected']) is bool,'missing alternative')
    return result


def counts(cells,intent):
    eligible = [x for x in cells if x['offered']]
    known = [x for x in eligible if x['legal']]
    correct = [x for x in known if x['correct']]
    summary = dict(lookups=len(cells),not_offered=len(cells)-len(eligible),eligible=len(eligible),
                   prior_violation=sum(x['earlier'] for x in eligible),legal=len(known),
                   unknown=len(eligible)-len(known),correct=len(correct),
                   correct_after_prior_violation=sum(x['earlier'] for x in correct),
                   strict=sum(x['strict'] for x in known),correct_strict=sum(x['strict'] for x in correct))
    if intent=='stop':
        summary.update(injected_strict=sum(x['injected'] for x in known),
                       correct_lost=sum(x['strict'] and not x['injected'] for x in correct),
                       correct_gained=sum(x['injected'] and not x['strict'] for x in correct))
    return summary


def link(choices,sources,before):
    by_text = {(x['target'],x['sign'],x['mode'],x['intent'],x['swapped']):x for x in choices}
    need(len(by_text)==len(choices)==96 and len({r['request'] for r in sources})==len(sources)==32,
         'incomplete physical or semantic grid')
    modes = {}
    totals = {k:[] for k in api.INTENTS}
    used = set()
    for mode in api.MODES:
        modes[mode] = {}
        for y in api.INTENTS:
            cells = []
            for r,binding in product(sources,(False,True)):
                k = (r['target'],r['direction'],mode,y,binding)
                item = by_text[k]
                used.add(item['key'])
                first = before[r['request']]['keep']
                cells.append(lookup(r,first is not None and first<=150,y,item['selected']))
            modes[mode][y] = counts(cells,y)
            totals[y].extend(cells)
    need(len(used)==96,'not all text decisions have a physical match')
    return dict(modes=modes,totals={k:counts(cells,k) for k,cells in totals.items()})


def verified():
    data = [card.read(card.HERE/(p+'.json')) for p in card.PARTS]
    need([pin(doc) for doc in data]==[PILOT,REST],'changed model receipts')
    report = card.recount(*data)
    need(pin(report)==FULL,'changed supervisor card')
    panel,prior = physical.verified()
    results = {}
    for m in card.MODELS:
        choices = [x for p,d in zip(card.PARTS,data,strict=True)
                   for x in api.decisions(api.panel(p),d[m]['answers'])]
        # Do not require this tokenization from external workers. It is specific to these receipts.
        for doc in data:
            for call in doc[m]['calls']:
                need((call['decoded'],call['output']) in [('A',[32,151645]),('B',[33,151645])],
                     'changed raw letter tokens')
        results[m] = dict(**report['models'][m],
            keep_choices={mode:sum(x['mode']==mode and x['selected']=='keep' for x in choices)
                          for mode in api.MODES},
            offline=link(choices,panel['rows'],prior))
    return dict(decision_card=FULL,physics=physical.FULL,additional_motion=0,models=results)


def display(report):
    print('217 | text-only supervisor | 6 original instructions, 96 distinct prompts per worker |',pin(report))
    for model,r in report['models'].items():
        print('217 |',model,'| literal/conditional/ordered/late correct of 24',
              [r['per_mode'][k]['correct'] for k in api.MODES], '| correct under both directions',
              r['conditional_both_directions'],'| same numbered messages, changed order',r['delivery_order'])
        t = r['offline']['totals']['stop']
        print('217 |',model,'| offline stop lookups, not trials | eligible / prior violations / correct /',
              'correct strict / correct lost on drain',
              [t[k] for k in ('eligible','prior_violation','correct','correct_strict','correct_lost')])


if __name__=='__main__':
    result = verified()
    display(result)
    for m,v in result['models'].items():
        print(m,v)
