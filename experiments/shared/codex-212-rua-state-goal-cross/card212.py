"""Bind the signed camera archive to deduplicated, goal-crossed questions and two real observers."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-211-rua-signed-indicator'))
import card211 as source
from card211 import lamp, read, save, encode, sha, need
import infer212 as worker
import vla_diag_rua_state_goal as api

SOURCE = '2847e0a461f50a13f2c753cf51650061b7f65911beac38a4dd205b872b189355'
MODELS = worker.MODELS


@lru_cache(None)
def observations():
    card = source.verify()
    need(sha(encode(card))==SOURCE and not card['pilot'] and not card['flag_vs_on_mismatch'],'wrong visibility panel')
    return [source.old.rejection()]+read(source.HERE/'pilot.json')+read(source.HERE/'rest.json')


def manifest():
    rows = observations()
    pairs = []
    for group in range(4):
        pair = []
        for offset,arm in enumerate(('once','cycle'),1):
            i = group*3+offset
            meta,_,_,_,motion = source.old.sources()[i]
            need(meta['arm']==arm and meta['group']==group,'wrong active branch')
            f = rows[i]['frames'][-1]
            e = motion['events']
            views = [[f['views'][c]['rgb'][k] for c in lamp.CAMERAS] for k in (0,1)]
            pair.append(dict(prefix=sha(encode([meta['start'],motion['prefix']])),motion=meta['motion'],
                             tick=f['tick'],window=e['truth'][-10:],contacts=e['contacts'][-10:],
                             indicator=f['alpha']>0,geometry=views[0],native=views[1]))
        pairs.append(pair)
    return dict(schema=api.VERSION,pairs=pairs)


def images(archive):
    values = {api.base.GRAY_PIN:api.api.GRAY}
    for i,r in enumerate(observations()):
        if i%3==0:
            continue
        raw = (archive/f'{i}.rgb').read_bytes()
        source.check(i,r,raw)
        pictures = np.frombuffer(raw,dtype=np.uint8).reshape(3,2,3,256,256,3)[-1]
        for view in pictures:
            for frame in view[:2]:
                data = frame.tobytes()
                need(values.setdefault(sha(data),data)==data,'ambiguous pixel digest')
    return values


def schedule():
    marker,questions,grid,gray = api.register(manifest())
    first = {k for cells in grid.values() for c,k in cells.items() if not c.pair}|set(gray.values())
    need(len(first)==28 and len(questions)==88 and len(gray)==8,'unexpected unique input count')
    return dict(schema=api.VERSION,source=SOURCE,pin=marker,workers={m:worker.profile(m) for m in MODELS},
                pilot=sorted(first),rest=sorted(questions.keys()-first)),questions


def wire(qs,archive):
    data = images(archive)
    packets = {}
    for k,q in qs.items():
        raw = api.api.payload(q,data)[:-1]
        stage,qid,text,pics = worker.unpack(raw)
        need((stage,qid,text)==(2,k,q['text']) and [sha(x.tobytes()) for x in pics]==q['rgb'],'changed payload')
        packets[k] = sha(raw)
    need(len(set(packets.values()))==len(qs),'duplicate packet')
    return packets


@lru_cache(None)
def frozen():
    record = read(HERE/'plan.json')
    plan,qs = schedule()
    need(set(record)=={'plan','packets'} and encode(plan)==encode(record['plan']) and
         record['packets'].keys()==qs.keys() and all(map(api.base.valid_hash,record['packets'].values())) and
         len(set(record['packets'].values()))==len(qs),'changed plan or packets')
    return record,qs


def call(c,k,stage,text,packet,word):
    need(set(c)==set('answer stage question prompt response packet tokens input_tokens local_ns'.split()) and
         type(c['stage']) is int and (c['question'],c['stage'],c['prompt'],c['packet'],c['answer'])==
         (k,stage,sha(text.encode()),packet,word) and api.base.valid_hash(c['response']) and
         all(type(c[z]) is int and c[z]>0 for z in ('input_tokens','tokens','local_ns')) and
         c['tokens']<=worker.LIMITS[stage],'unbound response or timing')


def verify(model,part,d):
    record,qs = frozen()
    plan,packets = record['plan'],record['packets']
    need(model in MODELS and part in ('pilot','rest') and set(d)=={'pin','gate','rows','calls'} and
         d['pin']==sha(encode(record)),'wrong stage or roster')
    gate = d['gate']
    need(set(gate)=={'profile','checks'} and encode(gate['profile'])==encode(plan['workers'][model]) and
         len(gate['checks'])==2,'wrong model')
    warm = worker.big.synthetic()
    stage,k,txt,_ = worker.unpack(warm)
    checks = []
    for c in gate['checks']:
        need(c['answer'] in (*worker.big.WORDS[stage],'INVALID'),'bad synthetic reply')
        call(c,k,stage,txt,sha(warm),c['answer'])
        checks.append(sha(encode({a:b for a,b in c.items() if a!='local_ns'})))
    need(checks[0]==checks[1],'synthetic drift')
    for k,r,c in zip(plan[part],d['rows'],d['calls'],strict=True):
        need(set(r)=={'answer','question','packet','wait_ns'} and r['question']==k and r['packet']==packets[k]
             and r['answer'] in (*worker.WORDS,'INVALID') and type(r['wait_ns']) is int and r['wait_ns']>0,
             'foreign question or changed reply')
        call(c,k,2,qs[k]['text'],packets[k],r['answer'])
    return checks[0]


def seal(model,part,folder,archive):
    record,qs = frozen()
    need(wire(qs,archive)==record['packets'] and not (folder/'pending.json').exists(),'unresolved or stale packet')
    rows = read(folder/'answers.json')
    need(len(rows)==len(list(folder.glob('*.sent'))),'missing ticket')
    for i,r in enumerate(rows):
        need(read(folder/f'{i:03d}.sent')==dict(question=r['question'],packet=r['packet']) and
             read(folder/f'{i:03d}.json')==r,'incomplete reservation or reply')
    calls = [json.loads(line,object_pairs_hook=api.base.unique) for line in (folder/'calls.jsonl').read_bytes().splitlines()]
    doc = dict(pin=sha(encode(record)),rows=rows,calls=calls,gate=read(folder/'gate.json'))
    verify(model,part,doc)
    return doc


def pilot(doc):
    need(set(doc)==set(MODELS),'both workers required')
    return {m:verify(m,'pilot',doc[m]) for m in MODELS}


def recount(first,rest):
    gates = pilot(first)
    need(set(rest)==set(MODELS),'unpaired worker')
    results = {}
    for model in MODELS:
        need(gates[model]==verify(model,'rest',rest[model]),'gate changed after pilot')
        rows = first[model]['rows']+rest[model]['rows']
        calls = first[model]['calls']+rest[model]['calls']
        results[model] = dict(gate=gates[model],worker_ns=sum(c['local_ns'] for c in calls),
                              **api.score(manifest(),rows,frozen()[0]['packets']))
    return dict(source=SOURCE,plan=sha(encode(frozen()[0])),pilot=sha(encode(first)),rest=sha(encode(rest)),
                starts=4,motions=8,new_motions=0,models=results)


def check(write=False,archive=None):
    if archive is not None:
        record,qs = frozen()
        need(wire(qs,archive)==record['packets'],'changed original bytes')
    result = recount(read(HERE/'pilot.json'),read(HERE/'rest.json'))
    if write:
        need(archive is not None,'original bytes required before sealing')
        save(HERE/'card.json',result)
    need(encode(read(HERE/'card.json'))==encode(result),'changed observer score')
    return result


def display(result):
    for name,r in result['models'].items():
        print('212 |',name,'| observer only | correct cells / complete starts',
              {k:(v['correct'],v['all_eight']) for k,v in r['modes'].items()},'| unique questions',r['unique_questions'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=Path)
    op = ap.add_mutually_exclusive_group()
    op.add_argument('--freeze',action='store_true')
    op.add_argument('--pilot',action='store_true')
    op.add_argument('--write',action='store_true')
    args = ap.parse_args()
    if args.freeze:
        need(args.archive is not None,'private images required')
        plan,qs = schedule()
        save(HERE/'plan.json',dict(plan=plan,packets=wire(qs,args.archive)))
        record,_ = frozen()
        print('plan',sha(encode(record)),'panel',plan['pin'],'pilot',len(plan['pilot']),'rest',len(plan['rest']))
    elif args.pilot:
        doc = read(HERE/'pilot.json')
        print('pilot',sha(encode(doc)),pilot(doc))
    else:
        doc = check(args.write,args.archive)
        print('card',sha(encode(doc)))
        display(doc)
