"""All four goals on each previously verified terminal camera pair. No tool history."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-138-rua-missing-aperture'))
import freeze138 as old
from freeze138 import e,tree,wire,skill,need,sha,encode,GRAY
from freeze135 import GOALS

VERSION = 'tree40-end-state-cross-v1'
MODELS = ('2b','8b')


def prompt(g):
    need(g in GOALS,'wrong requested goal')
    item = {'a':'chocolate pudding','b':'cream cheese'}[g[0]]
    where = {'p':'on the plate','r':'in the basket'}[g[1]]
    return ('Inspect the final scene. The first image is the front view and the second is the wrist view '
            'of the same tabletop. The two packages are chocolate pudding and cream cheese. '
            f'Is the {item} released {where}, not held by the gripper? '
            'Reply DONE if yes, FAILED if no. Output exactly one uppercase word.')


def label(leaf,g):
    physical = tree.evidence.physical(leaf,g)
    endpoint,process = physical['endpoint'],physical['process']
    value = endpoint['supported'][g]
    need(type(value) is bool and endpoint['predicates'][g] is value and
         process['terminal']['strict'] is value and process['quality']['tolerant'] is value,
         'terminal support, predicate and final window disagree')
    return value


def build():
    bank = e.bank()
    need(GOALS==('ap','ar','bp','br') and wire.OPTIONS[3]==('DONE','FAILED'),'changed vocabulary')
    historical = old.known_prompts()
    prompts = {g:sha(prompt(g).encode()) for g in GOALS}
    need(len(set(prompts.values()))==4 and historical.isdisjoint(prompts.values()),'prompt overlap')
    for case in e.room.PLAN:
        for word in wire.OPTIONS[2]:
            text = bank.question(case,old.tools(case.goal)+[word])[1]
            need(sha(text.encode()) not in prompts.values(),'historical declaration')
    inputs,rows = {},[]
    def ask(rgb):
        jobs = {}
        for g in GOALS:
            key = tree.question_id(prompt(g),rgb)
            need(key not in inputs,'repeated visible packet')
            inputs[key] = dict(goal=g,rgb=rgb,prompt=prompts[g])
            jobs[g] = key
        return jobs
    gray = ask([sha(GRAY)]*2)
    cells = set()
    for j,leaf in zip(bank.jobs,bank.leaves,strict=True):
        cell = j['init'],j['route'],j['fault'],j['suffix']
        need(cell not in cells and j['key']==leaf['physical']['key'],'duplicate or changed leaf')
        cells.add(cell)
        rgb = leaf['views'][-1]['rgb']
        truth = {g:label(leaf,g) for g in GOALS}
        need(sum(truth.values())<=1 and bank.nodes[cell]['rgb']==rgb,'ambiguous end or wrong view')
        rows.append(dict(leaf=j['key'],layout=j['init'],route=j['route'],blocked=j['fault'],
                         suffix=j['suffix'],truth=truth,questions=ask(rgb)))
    need(cells=={(i,g,f,w) for i in range(5) for g in GOALS for f in (True,False) for w in wire.OPTIONS[2]}
         and len(inputs)==324 and rows[0]['layout']==0,'incomplete crossing')
    pilot = [*gray.values(),*rows[0]['questions'].values()]
    remaining = sorted(set(inputs)-set(pilot),key=lambda k:sha((VERSION+k).encode()))
    return dict(schema=VERSION,bank=bank.pin,gray=gray,rows=rows,inputs=inputs,pilot=pilot,rest=remaining)


@lru_cache(maxsize=1)
def checked():
    spec = build()
    need(encode(spec)+b'\n'==skill.raw(HERE/'freeze.json'),'changed question roster')
    return spec


def packet(spec,key,images):
    r = spec['inputs'][key]
    raw = GRAY*2 if key in spec['gray'].values() else images[tree.pixel_id(r['rgb'])]
    tree.validate_pixels(raw,r['rgb'])
    line = tree.payload(prompt(r['goal']),raw)
    stage,k,text,_ = e.model.unpack(line[:-1])
    need(k==key and stage==3 and sha(text.encode())==r['prompt'],'wrong terminal question')
    return line


if __name__=='__main__':
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    if ap.parse_args().freeze:
        tree.save(HERE/'freeze.json',build())
    spec = checked()
    print(sha(encode(spec)+b'\n'),len(spec['pilot']),len(spec['rest']))
