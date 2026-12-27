"""Recount the six independent inputs and project a fixed rule, not 72 new model decisions."""
from __future__ import annotations

import argparse
from itertools import combinations
import json
from pathlib import Path

from prepare128 import HERE, encode, locked, need, sha, suite, worker_pin
from vla_diag_rua_visual import answer, rate

PLAN = '7e521c6db912864efaf6092fd81527173216f7c60825be86f92f9410ed221e35'
EVIDENCE = '869c9a38886dca0fec491e4f0952582525207105c28e7227ff2846c4f41e3c1e'
VIEWS = {'both':(0,1),'front':(0,),'wrist':(1,)}


def validate(distances,n):
    need(set(distances)=={'actual','swapped'} and n in (1,2), 'invalid distance control')
    bound = 16*16*3*(16*16*255*n)**2
    for row in distances.values():
        need(set(row)=={'plate','basket'} and all(type(v) is list and len(v)==2 and
             all(type(x) is int and 0<=x<=bound for x in v) for v in row.values()), 'unbounded distance')
    a,b = distances['actual'],distances['swapped']
    need(a['plate']==b['basket'] and a['basket']==b['plate'], 'wrong reversal')


def choice(row,channels):
    p,b = [sum(row[k][i] for i in channels) for k in ('plate','basket')]
    return None if p==b else 'plate' if p<b else 'basket'


def evaluate(spec,rows,predictions):
    states = spec['states']
    layout = {r['index']:r['layout'] for r in rows}
    need(set(predictions)==set(layout)==set(range(6)) and all(v in (None,'plate','basket')
         for v in predictions.values()),'missing or unknown receiver')
    right = {i:v==states[i]['landing'] for i,v in predictions.items()}
    pairs = [(i,k) for i,k in combinations(range(6),2) if states[i]['group']==states[k]['group']]
    need(len(pairs)==3 and all(layout[i]==layout[k] and states[i]['landing']!=states[k]['landing']
                               for i,k in pairs),'unexpected paired starts')
    counts = {str(k):dict(correct=rate(right[i] for i in range(6) if layout[i]==k),
              invalid=sum(layout[i]==k and predictions[i] is None for i in range(6))) for k in (0,1)}
    # Only a predicted class, a desired destination and a button mapping.
    # Never consult the displayed history or judge to decide whether to open.
    buttons = []
    for j in spec['jobs']:
        guess = predictions[j['index']]
        buttons.append('INVALID' if guess is None else answer(guess,j['want'],j['first']))
    logs = suite.score126.score(spec,buttons)
    cross = suite.visible_cross(spec,buttons)
    both = rate(right[i] and right[k] for i,k in pairs)
    need(cross['four']['pass_rate']['n']==4*both['n'] and cross['eight']['pass_rate']['n']==2*both['n'] and
         all(v['single']['n']==4*sum(right.values()) for v in logs['tracks'].values()), 'projection count mismatch')
    return dict(receiver=rate(right.values()),invalid=list(predictions.values()).count(None),
                by_layout=counts,paired=both,projection=logs,cross=cross)


def measure(spec,rows,docs):
    need(len(rows)==len(docs)==6,'need all six measurements')
    predictions = {k:{v:{} for v in VIEWS} for k in ('actual','swapped')}
    for r,doc in zip(rows,docs,strict=True):
        need(set(doc)=={'request','worker','distances'} and doc['request']==r['request'] and
             doc['worker']==worker_pin(), 'unbound result')
        validate(doc['distances'],len(r['examples'])//2)
        for mode in predictions:
            for view,ch in VIEWS.items():
                predictions[mode][view][r['index']] = choice(doc['distances'][mode],ch)
    results = {mode:{v:evaluate(spec,rows,p) for v,p in data.items()} for mode,data in predictions.items()}
    return dict(plan=PLAN,measurements=sha(encode(docs)+b'\n'),inputs=6,layouts=2,projections_per_condition=72,
                new_model_calls=0,new_episodes=0,results=results)


def check(folder=None):
    spec,rows = locked(PLAN)
    evidence = HERE/'distances.json'
    card = HERE/'card.json'
    if folder is not None:
        need({p.name for p in folder.iterdir()}=={r['request'] for r in rows}, 'unexpected trial directory')
        docs = [json.loads((folder/r['request']/'result.json').read_bytes()) for r in rows]
        result = measure(spec,rows,docs)
        for path,x in ((evidence,docs),(card,result)):
            with path.open('xb') as out:
                out.write(encode(x)+b'\n')
    raw = evidence.read_bytes().replace(b'\r\n',b'\n')
    result = measure(spec,rows,json.loads(raw))
    need(EVIDENCE==sha(raw)==result['measurements'] and encode(result)+b'\n'==card.read_bytes().replace(b'\r\n',b'\n'),
         'changed evidence or results')
    return result


def display(card):
    for k,group in card['results'].items():
        for name,r in group.items():
            print('128 |',k,name,'| receiver',r['receiver']['n'],'/6 invalid',r['invalid'],
                  '| both receivers',r['paired']['n'],'/3 | both histories and images',
                  r['cross']['four']['pass_rate']['n'],'/12 | also both orders',r['cross']['eight']['pass_rate']['n'],'/6')


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--export',type=Path)
    display(check(p.parse_args().export))
