"""Matched sibling states after correct routing. No input labels or physical outcomes go to a worker."""
from __future__ import annotations

import argparse
from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-137-rua-tree-real-worker'))
import card137
import exam137 as e
from exam137 import encode, need, room, sha, skill, tree, wire
from freeze135 import tools
import run134

VERSION = 'tree40-aperture-138-v1'
ARMS = ('intact','missing','gray')
MODELS = ('2b','8b')
GRAY = bytes([127])*tree.SIZE
OLD = '9a00658ce5508b96c2f6984a81679c43f45f5b25e1a36749b953724e9537e79a'


@lru_cache(maxsize=1)
def previous():
    need(card137.checked()['ledger']==OLD,'unexpected source')
    prior = {n:{} for n in MODELS}
    for doc in skill.read(e.HERE/'receipts.json').values():
        for c in doc['calls']:
            if c['stage']==2:
                prior['2b'][c['question']] = dict(answer=c['answer'],response=c['response'],source='137')
    for r in run134.parents()[1]:
        v = r['row']['online']['decisions'][2]
        q = r['queries'][2]
        k = sha(bytes.fromhex(q['prompt']+''.join(v['rgb'])))
        prior['8b'][k] = dict(answer=q['reply']['choice'],response=q['reply']['response'],source='131')
    for r in json.loads(gzip.decompress((run134.HERE/'paths.json.gz').read_bytes()))['records']:
        v = r['row']['online']['decisions'][2]
        q = r['calls'][1]['fresh']
        k = sha(bytes.fromhex(q['prompt']+''.join(v['rgb'])))
        need(k not in prior['8b'],'repeated 8B decision')
        prior['8b'][k] = dict(answer=q['reply']['choice'],response=q['reply']['response'],source='134')
    return prior


def known_prompts():
    old = set()
    for folder,name,field in [('codex-099-rua-atlas-release-feedback','decisions.json','inputs'),
            ('codex-123-rua-visual-switch','inputs.json','jobs'),('codex-126-rua-command-history','inputs.json','jobs')]:
        old.update(row['prompt'] for row in json.loads((HERE.parent/folder/name).read_bytes())[field])
    old.update(row['prompt'] for row in run134.e.locked()[0]['entries'].values())
    return old


def hide(text):
    new,n = re.subn(r'(?m)^Current gripper opening: [01]\.\d{3}$','Current gripper opening: unavailable',text)
    need(n==1,'unexpected aperture field')
    return new


def build():
    bank = e.bank()
    before = previous()
    old = known_prompts()
    cells,inputs,texts = [],{},{}
    for i,case in enumerate(room.PLAN):
        words = tools(case.goal)
        key,text,rgb = bank.question(case,words)
        prefix = tree.node(case,words)
        hand = bank.pre_release[prefix,case.goal]
        outcomes = {}
        for action in wire.OPTIONS[2]:
            r = bank.ends[tree.node(case,words+[action])]
            p = tree.evidence.physical(r,case.goal)
            outcomes[action] = dict(leaf=r['physical']['key'],strict=p['process']['terminal']['strict'],
                                    tolerant=p['process']['quality']['tolerant'])
        refs = {}
        for mode in ARMS:
            prompt = text if mode=='intact' else hide(text)
            views = rgb if mode!='gray' else [sha(GRAY)]*2
            k = tree.question_id(prompt,views)
            entry = dict(prompt=sha(prompt.encode()),rgb=views,mode=mode)
            need(k==key if mode=='intact' else entry['prompt'] not in old,'unexpected prompt overlap')
            need(inputs.setdefault(k,entry)==entry and texts.setdefault(k,prompt)==prompt,'different public packets')
            refs[mode] = k
        cells.append(dict(index=i,condition=case.key,refs=refs,hand=hand,outcomes=outcomes))
    for a,b in zip(cells[::2],cells[1::2],strict=True):
        x,y = a['hand'],b['hand']
        need(x['prefix']==y['prefix'] and not x['changed'] and y['changed']==list(range(221,241)) and
             a['refs']['gray']==b['refs']['gray'] and a['refs']['missing']!=b['refs']['missing'] and
             texts[a['refs']['missing']]==texts[b['refs']['missing']],'not a matched pair')
        a['eligible'] = b['eligible'] = not x['held'] and y['target_mask']==3
    reused = {m:{k:before[m][k] for k in inputs if k in before[m]} for m in MODELS}
    jobs = {m:[k for k in inputs if k not in reused[m]] for m in MODELS}
    need(len(inputs)==88 and len(reused['8b'])==40 and len(reused['2b'])==30 and all(
         inputs[k]['mode']=='intact' for keys in reused.values() for k in keys),'unknown input roster')
    return dict(schema=VERSION,bank=bank.pin,ledger=OLD,cells=cells,inputs=inputs,reused=reused,jobs=jobs),texts


@lru_cache(maxsize=1)
def checked():
    spec,texts = build()
    need(encode(spec)+b'\n'==skill.raw(HERE/'freeze.json'),'unregistered inputs')
    return spec,texts


def packet(spec,texts,key,images):
    row = spec['inputs'][key]
    raw = GRAY*2 if row['mode']=='gray' else images[tree.pixel_id(row['rgb'])]
    line = tree.payload(texts[key],raw)
    stage,k,text,_ = e.model.unpack(line[:-1])
    need(k==key and stage==2 and sha(text.encode())==row['prompt'],'unmatched question')
    return line


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--freeze',action='store_true')
    if ap.parse_args().freeze:
        tree.save(HERE/'freeze.json',build()[0])
    data,_ = checked()
    print('roster',sha(encode(data)+b'\n'),'distinct',len(data['inputs']),'eligible',
          sum(x['eligible'] for x in data['cells'][::2]),'new',{k:len(j) for k,j in data['jobs'].items()})
