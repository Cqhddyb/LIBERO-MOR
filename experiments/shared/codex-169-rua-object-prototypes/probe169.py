"""Prepare, dispatch and recount a four-example visual control. Each packet is used once."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-168-rua-held-object'))
import exam168 as source
from exam168 import panel as p, encode, need, sha, skill, tree
from panel164 import b as bank

VERSION='held-prototype-v1'
WORKER=HERE/'worker169.py'
SPLITS=('living_transfer','main')
CAMERAS={'both':(0,1),'front':(0,),'wrist':(1,)}


@lru_cache(None)
def design():
    source.session.keys('all')
    rows=p.frozen()[0]['rows']
    train=[i for i,r in enumerate(rows) if r['split']=='living_dev']
    need(train==[0,1,2,3],'unexpected examples')
    labels=[]
    for i in train:
        job,_=bank.source(bank.indices(i)[0])
        idx=('PUDDING','CHEESE').index(job['tools'][0])
        need(rows[i]['item']==p.OBJECTS[idx] and job['init']==0,'example command mismatch')
        labels.append(idx)
    header=dict(version=VERSION,source=source.PIN,worker=sha(skill.raw(WORKER)),
                labels=labels,examples=[r['rgb'] for r in rows[:4]])
    test=[i for i,r in enumerate(rows) if r['split'] in SPLITS]
    first=[i for i in test if rows[i]['split']=='living_transfer' and rows[i]['layout']==1 and rows[i]['landing']=='plate']
    order=first+[i for i in test if i not in first]+[None]
    need(len(first)==2 and len(set(order))==len(order)==23,'unexpected roster')
    entries=[]
    for i in order:
        rgb=p.GRAY if i is None else rows[i]['rgb']
        entries.append(dict(index=i,rgb=rgb,key=sha(encode([header,rgb]))))
    need(len({tree.pixel_id(r['rgb']) for r in entries+rows[:4]})==27,'training/test overlap')
    return dict(header,entries=entries)


def packet(spec,r,data):
    def rgb(keys):
        raw=data[tree.pixel_id(keys)]
        tree.validate_pixels(raw,keys)
        return raw
    return bytes(spec['labels'])+b''.join(rgb(keys) for keys in spec['examples']+[r['rgb']])


def plan(images=None):
    spec=design()
    if images is None:
        pins=skill.read(HERE/'plan.json')['packets']
    else:
        pins=[sha(packet(spec,r,images)) for r in spec['entries']]
    need(len(pins)==len(set(pins))==23 and all(len(h)==64 and bytes.fromhex(h).hex()==h for h in pins),
         'packet identity drift')
    return dict(spec,packets=pins)


def frozen(pin,images=None):
    doc=plan(images)
    need(encode(doc)+b'\n'==skill.raw(HERE/'plan.json') and sha(encode(doc))==pin,'unexpected roster')
    return doc


def independent(raw):
    # Sum each square using two independent strided reductions, not a 7-D reshape.
    pixels=np.frombuffer(raw,offset=4,dtype=np.uint8).reshape(5,2,256,256,3)
    cuts=np.arange(0,256,16)
    sums=np.add.reduceat(np.add.reduceat(pixels,cuts,axis=3,dtype=np.int64),cuts,axis=2)
    d=[]
    for label in (0,1):
        a,b=[sums[i] for i,l in enumerate(raw[:4]) if l==label]
        diff=(sums[-1]-a)+(sums[-1]-b)
        d.append([int(v.ravel()@v.ravel()) for v in diff])
    return dict(actual=d,reversed=d[::-1])


def verify(row,doc,i):
    entry=doc['entries'][i]
    need(set(row)=={'key','packet','result'} and row['key']==entry['key'] and row['packet']==doc['packets'][i],
         'wrong observation')
    r=row['result']
    need(set(r)=={'actual','reversed'} and len(r['actual'])==2 and encode(r['actual'][::-1])==encode(r['reversed'])
         and all(len(d)==2 and all(type(v) is int and 0<=v<=(2*255*256)**2*3*256 for v in d)
                 for d in r['actual']),'invalid distance or label control')


def check(block,doc,prior=None,images=None):
    ids=range(2) if prior is None else range(2,23)
    need(set(block)=={'roster','pilot','rows'} and block['roster']==sha(encode(doc)) and block['pilot']==prior,
         'wrong partition')
    for i,row in zip(ids,block['rows'],strict=True):
        verify(row,doc,i)
        if images is not None:
            raw=packet(doc,doc['entries'][i],images)
            need(sha(raw)==row['packet'] and independent(raw)==row['result'],'image recount drift')
    return sha(encode(block))


def run(root,doc,images,pin=None):
    if pin is not None:
        pilot=skill.read(root/'pilot'/'complete.json')
        need(check(pilot,doc,images=images)==pin and pilot==skill.read(HERE/'pilot.json'),'wrong pilot')
    folder=root/('pilot' if pin is None else 'rest')
    if pin is None:
        root.mkdir(parents=True)
    folder.mkdir()
    rows=[]
    for i in (range(2) if pin is None else range(2,23)):
        entry=doc['entries'][i]
        raw=packet(doc,entry,images)
        identity=dict(key=entry['key'],packet=sha(raw))
        need(identity['packet']==doc['packets'][i],'unmatched input')
        tree.save(root/(entry['key']+'.sent'),identity)
        with tempfile.TemporaryDirectory() as tmp:
            reply=subprocess.check_output([sys.executable,'-I','-B',str(WORKER)],input=raw,cwd=tmp,timeout=45)
        result=json.loads(reply,object_pairs_hook=tree.strict_object)
        need(reply.replace(b'\r\n',b'\n')==encode(result)+b'\n' and result==independent(raw),'different distances')
        row=dict(identity,result=result)
        verify(row,doc,i)
        tree.save(folder/f'{i:02d}.json',row)
        rows.append(row)
    block=dict(roster=sha(encode(doc)),pilot=pin,rows=rows)
    print('verified',len(rows),check(block,doc,pin,images))
    tree.save(folder/'complete.json',block)


def prediction(dist,camera):
    a,b=[sum(v[i] for i in CAMERAS[camera]) for v in dist]
    return None if a==b else p.OBJECTS[int(b<a)]


def project(rows,guesses,gray):
    need(len(rows)==len(guesses),'missing decisions')
    answers={}
    def issue(refs,guess):
        for t,keys in refs.items():
            choice=guess if t=='identify' else ('direct' if t==guess else 'delegate')
            for j,k in enumerate(keys):
                answers[k]='INVALID' if guess is None else 'AB'[p.order(t,bool(j)).index(choice)]
    for r,g in zip(rows,guesses,strict=True):
        issue(r['refs'],g)
    neutral=p.frozen()[0]['gray']
    issue(neutral,gray)
    result=p.panel(rows,answers,neutral)
    n=sum(g==r['item'] for r,g in zip(rows,guesses,strict=True))
    both=sum(all(guesses[i]==rows[i]['item'] for i in pair) for pair in p.pairs(rows))
    need(result['rgb']['joint']['n']==both and result['rgb']['action']['correct']['n']==4*n and
         result['rgb']['identify']['correct']['n']==2*n,'bad action projection')
    return dict(correct=p.fraction(n,len(rows)),ties=guesses.count(None),pairs=p.fraction(both,len(p.pairs(rows))),
                projection=result['rgb']['joint'],gray=result['gray']['joint'])


def build(doc,pilot,rest):
    pin=check(pilot,doc)
    remaining=check(rest,doc,pin)
    records=pilot['rows']+rest['rows']
    source_rows=p.frozen()[0]['rows']
    views={}
    for labels in ('actual','reversed'):
        views[labels]={}
        for camera in CAMERAS:
            guesses={r['index']:prediction(item['result'][labels],camera)
                     for r,item in zip(doc['entries'],records,strict=True)}
            outputs={'gray_prediction':guesses[None]}
            for split in SPLITS:
                ids=[i for i,r in enumerate(source_rows) if r['split']==split]
                outputs[split]=project([source_rows[i] for i in ids],[guesses[i] for i in ids],guesses[None])
            views[labels][camera]=outputs
    return dict(version=VERSION,roster=sha(encode(doc)),pilot=pin,rest=remaining,examples=4,requests=23,
                physical_trials=0,model_inferences=0,views=views)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('living_zip',type=Path)
    ap.add_argument('main_packets',type=Path)
    ap.add_argument('--freeze',action='store_true')
    ap.add_argument('--roster')
    ap.add_argument('--out',type=Path)
    ap.add_argument('--pilot-pin')
    a=ap.parse_args()
    data=source.session.images((a.living_zip,a.main_packets))
    if a.freeze:
        need(not (a.out or a.roster or a.pilot_pin),'freeze separately')
        doc=plan(data)
        tree.save(HERE/'plan.json',doc)
        print(sha(encode(doc)))
    else:
        need(a.out and a.roster,'fresh output and roster required')
        run(a.out,frozen(a.roster,data),data,a.pilot_pin)
