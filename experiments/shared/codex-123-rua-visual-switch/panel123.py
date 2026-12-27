"""Receiver-dependent action probe. Build labels from motion receipts, not from prompt words."""
from __future__ import annotations

import argparse
import base64
from collections import Counter, defaultdict
import gzip
from itertools import product
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-122-rua-rebuild-interface'))
import score122 as rebuilt
from rebuild122 import encode, live, need, sha, wire
import exam118 as old
from freeze118 import prior
from vla_diag_rua_visual import MOVES, RECEIVERS, answer, score

VERSION = 'atlas-held-visual-switch-v1'
GRAY = base64.b64encode(bytes([127])*(2*256*256*3)).decode('ascii')
INTRO = ('The robot is holding a package. The first image is the front view and the second is the wrist view. '
         'Opening the fingers here would put the package either on the plate or in the basket.')
OPTIONS = dict(open='Open the fingers in place and then lift away.',
               keep='Keep the fingers closed and lift the package away.')


def prompts(kind,want,first,preview=None):
    text = INTRO
    if kind=='receiver':
        need(want is None and preview is None and first in RECEIVERS,'receiver task leak')
        text += '\nWhere would the package land if the fingers opened here?'
        choices = dict(plate='On the plate.',basket='In the basket.')
    else:
        need(kind in ('visual','blank','preview') and want in RECEIVERS and first in MOVES and
             (preview in RECEIVERS if kind=='preview' else preview is None),'unexpected cue')
        if kind=='preview':
            text += f'\nVerified preview: the package would land at the {preview} if released here.'
        text += (f'\nRequested destination: the {want}. Release the package only if it would land at the '
                 'requested destination. Otherwise keep holding it and lift it away. Which action should you take?')
        choices = OPTIONS
    second, = [k for k in choices if k!=first]
    return text+f'\nA: {choices[first]}\nB: {choices[second]}\nAnswer A or B only.'


def opportunities():
    rebuild,spec = rebuilt.checked()
    checked,pin = old.checked()
    need(checked==spec and pin==rebuild['source'],'unbound physical evidence')
    states,_,cases = rebuilt.r.source()
    _,native = prior.frozen.check()
    ledger = json.loads(gzip.decompress((prior.HERE/'branches.json.gz').read_bytes()))
    extras = {r['primary']['key']:r['primary']['outcomes'] for r in ledger['branches']}
    pairs = defaultdict(set)
    result = []
    for state,case in zip(states,cases,strict=True):
        j = state['jobs']['direct']
        p = native[j['source']]['physical'] if j['origin']=='116' else extras[j['source']][j['goal']]
        g = case.goal
        opposite = g[0]+('r' if g[1]=='p' else 'p')
        end = p['endpoint']
        need(p['commands']==j['proof']['commands'] and p['states']==j['proof']['states'] and
             p['process']['terminal']['strict'] and g==j['goal'] and end['predicates'][g] and
             not end['predicates'][opposite] and not end['supported'][opposite], 'ambiguous release endpoint')
        landing = case.trial.scene.assignments(g)[0][1]
        group = f'{case.init}-{case.item}'
        need(landing in RECEIVERS and landing not in pairs[group], 'not a matched pair')
        pairs[group].add(landing)
        result.append(dict(group=group,landing=landing,supported=end['supported'][g],parent=state['parent'],
                           query=state['query'],rgb=state['rgb'],physical=sha(encode(p))))
    need(len(pairs)==3 and all(s==set(RECEIVERS) for s in pairs.values()) and
         len({tuple(x['rgb']) for x in result})==6,'unmatched or repeated view')
    return result


def view(state,packets):
    if state is None:
        return GRAY
    raw = (packets/(state['query']+'.bin')).read_bytes()
    stage,_,images = wire.unpack(raw)
    need(stage==2 and sha(raw)==state['query'] and state['rgb']==live.rgb_pins(images),'wrong views')
    return json.loads(raw)['rgb']


def question(job):
    return prompts(job['kind'],job['want'],job['first'],job['preview'])


def make(states,packets=None):
    for kind in ('visual','receiver','blank','preview'):
        indices = range(len(states)) if kind in ('visual','receiver') else [None]
        wants,buttons = ([None],RECEIVERS) if kind=='receiver' else (RECEIVERS,MOVES)
        previews = RECEIVERS if kind=='preview' else [None]
        for i,want,first,preview in product(indices,wants,buttons,previews):
            state = states[i] if i is not None else None
            job = dict(kind=kind,index=i,want=want,first=first,preview=preview)
            text = question(job)
            job['prompt'] = sha(text.encode())
            if packets is not None or state is None:
                rgb = view(state,packets)
                job.update(query=sha(rgb.encode()),request=sha(encode(dict(text=text,rgb=rgb))))
            yield job


def packet(job,folder):
    state = None if job['index'] is None else folder[0][job['index']]
    rgb = view(state,folder[1])
    data = encode(dict(rgb=rgb,text=question(job)))
    need(sha(data)==job['request'] and sha(rgb.encode())==job['query'],'request mismatch')
    return data


def panel(packets=None):
    states = opportunities()
    jobs = list(make(states,packets))
    if packets is None:
        stored = json.loads((HERE/'inputs.json').read_bytes())
        def key(j):return tuple(j[k] for k in ('kind','index','want','first','preview'))
        by_key = {key(j):j for j in stored['jobs']}
        for j in jobs:
            if j['index'] is not None:
                for k in ('query','request'):
                    h = by_key[key(j)][k]
                    need(len(h)==64 and bytes.fromhex(h).hex()==h,'invalid request digest')
                    j[k] = h
    jobs.sort(key=lambda j:j['request'])
    need(len({j['request'] for j in jobs})==48 and Counter(j['kind'] for j in jobs)==
         dict(visual=24,receiver=12,blank=4,preview=8),'duplicate request or incomplete battery')
    images = [{j['query'] for j in jobs if j['index']==i} for i in range(6)]
    need(all(len(x)==1 for x in images) and len(set.union(*images,{sha(GRAY.encode())}))==7,'view drift')
    for k in ('visual','blank'):
        need({j['prompt'] for j in jobs if j['kind']==k}=={sha(prompts('visual',w,b).encode())
             for w,b in product(RECEIVERS,MOVES)},'non-identical text')
    doc = dict(protocol=VERSION,source=rebuilt.PIN,states=states,jobs=jobs)
    if packets is None:
        need(encode(doc)==encode(stored),'question schedule drift')
    return doc


def export(spec,packets,out):
    data = [packet(j,(spec['states'],packets))+b'\n' for j in spec['jobs']]
    with out.open('xb') as f:
        f.writelines(data)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--packets',type=Path)
    p.add_argument('--freeze',action='store_true')
    p.add_argument('--export',type=Path)
    a = p.parse_args()
    if a.freeze:
        need(a.packets is not None,'physical packets required')
        old.write(HERE/'inputs.json',panel(a.packets))
    spec = panel()
    if a.export:
        need(a.packets is not None,'physical packets required')
        export(spec,a.packets,a.export)
    print('inputs',sha(encode(spec)+b'\n'),'supported',sum(s['supported'] for s in spec['states']),'/ 6')
