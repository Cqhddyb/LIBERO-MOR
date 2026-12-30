"""Commit choices before associating any execution. No contact or outcome input."""
import argparse
import base64
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan297 as p
from plan297 import need, sha, pin, read, write, encode, HERE
import vla_diag_rua_target_switch as worker

TRAIN = '56a442a913932110042f0d3cf0493a2041747ed3ad7842d65e142d69a627d131'


def invocation(task):
    # No flags, file paths or sibling requests from the evaluator are supplied to the worker.
    with tempfile.TemporaryDirectory() as scratch:
        b = subprocess.run([sys.executable,'-I','-B','-S',str(Path(worker.__file__).resolve())],cwd=scratch,
                           input=encode(task),stdout=subprocess.PIPE,check=True,timeout=30).stdout
    need(encode(json.loads(b))==b,'worker encoding')
    return json.loads(b)


def select(job,arm):
    name, = [n for n in p.pair(job) if p.group(n)==arm]
    return name


def sample(job,view,arm):
    need(view['key']==job['key'] and job['batch']==0,'wrong training item')
    name = select(job,arm)
    return [p.words(name),view['sensor'],view['sides'][name]]


def table(arm,views):
    need(pin(views)==TRAIN,'training stream changed')
    rows = [sample(j,v,arm) for j,v in zip(p.subset('train'),views,strict=True)]
    need(len(rows)==len({r[1] for r in rows})==16 and set(Counter((r[0],r[2]) for r in rows).values())=={4},
         'unbalanced exposure')
    return dict(version=worker.VERSION,samples=rows,weights=pin([worker.VERSION,rows]))


def query_key(name,view):
    return pin([p.words(name),view['sensor']])


def questions(arm,phase,jobs,views):
    for j,v in zip(jobs,views,strict=True):
        need(j['key']==v['key'],'wrong order')
        for n in ([select(j,arm)] if phase=='train' else p.pair(j)):
            yield j,n,v


def validate(arm,phase,model,decisions,views):
    if phase=='partial':
        import missing297
        jobs,expected = missing297.accepted()
        need(views==expected,'changed eligible set')
    else:
        jobs = p.subset(phase)
    records = list(questions(arm,phase,jobs,views))
    need(len({query_key(n,v) for _,n,v in records})==len(records),'duplicate packet')
    for (j,name,view),r in zip(records,decisions,strict=True):
        known = arm==p.group(name)
        need(set(r)=={'known','weights','query','nearest','l1','copy','exclude'} and r['known'] is known
             and r['weights']==model['weights'] and r['query']==query_key(name,view),'binding')
        i = r['nearest']
        need(type(i) is int and 0<=i<len(model['samples']),'unknown nearest')
        label,sensor,side = model['samples'][i]
        need((label==p.words(name))==known and r['copy']==side and
             r['exclude']==(side if known else p.SIDES[1-p.SIDES.index(side)]),'action mapping')
        need(type(r['l1']) is float and 0<=r['l1']<float('inf'),'distance')
        if phase=='train':
            need(known and side==view['sides'][name] and sensor==view['sensor'] and r['l1']==0,'failed fit')
        else:
            need(r['l1']>0 and view['sensor'] not in {e[1] for e in model['samples']},'train/test overlap')


def input_cache(root,jobs,views):
    cache = {}
    for j,v in zip(jobs,views,strict=True):
        raw = (root/'views'/j['key']/'depth.f32').read_bytes()
        need(sha(raw)==v['sensor'] and j['key']==v['key'] and v['sensor'] not in cache,'bad depth')
        cache[v['sensor']] = raw
    return cache


def independent(examples,question,decision):
    # Independent vectorized L1 check on the private bytes, not a second worker call.
    import numpy as np
    def data(x):
        return np.frombuffer(base64.b64decode(x['depth']),dtype='<f4').astype('float64')
    q = data(question)
    distances = np.array([np.abs(data(e)-q).sum() for e in examples])
    matches = np.array([e['instruction']==question['instruction'] for e in examples])
    if matches.any():
        distances[~matches] = np.inf
    i = int(distances.argmin())
    need(i==decision['nearest'] and abs(decision['l1']-distances[i])<1e-9,'independent neighbor mismatch')


def run(root,phase,seal):
    train = read(HERE/'train-views.json')
    if phase=='partial':
        import missing297, exposure297
        need(not (root/'choose-test').exists(),'a validation ticket exists')
        jobs,views = missing297.accepted()
        missing297.private_check(root/'views',jobs,views)
        need(exposure297.run(read(HERE/'coverage.json')['rows'])==read(HERE/'exposure.json'),'supervision mismatch')
    else:
        need(phase=='train' or not (HERE/'visibility-stop.json').exists(),'full test closed')
        views = train if phase=='train' else read(HERE/'test-views.json')
        jobs = p.subset(phase)
    need(pin(views)==seal and pin(train)==TRAIN,'wrong sensor seal')
    cache = input_cache(root,p.subset('train'),train)
    if phase in ('test','partial'):
        extra = input_cache(root,jobs,views)
        need(not set(cache)&set(extra),'repeated train view')
        cache.update(extra)
    folder = root/('choose-'+phase)
    folder.mkdir()
    result = {}
    for arm in p.GROUPS:
        model = table(arm,train)
        examples = [dict(worker.packet(text,cache[h]),side=s) for text,h,s in model['samples']]
        if phase=='train':
            with (folder/(arm+'.memory')).open('xb') as f:
                f.write(encode(examples))
            need(invocation(dict(examples=examples))==model,'learner receipt')
        else:
            need((root/'choose-train'/(arm+'.memory')).read_bytes()==encode(examples) and
                 read(HERE/'fit.json')[arm]['model']==model,'snapshot changed')
        decisions = []
        for i,(j,name,v) in enumerate(questions(arm,phase,jobs,views)):
            question = worker.packet(p.words(name),cache[v['sensor']])
            key = query_key(name,v)
            write(folder/f'{arm}-{i}.issued',dict(query=key,weights=model['weights']))
            d = invocation(dict(examples=examples,question=question))
            write(folder/f'{arm}-{i}.reply',d)
            independent(examples,question,d)
            decisions.append(d)
        validate(arm,phase,model,decisions,views)
        result[arm] = dict(model=model,decisions=decisions)
        print(phase,arm,len(decisions),model['weights'],pin(decisions),flush=True)
    write(folder/'complete.json',result)
    print('SEALED',pin(result))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('phase',choices=('train','partial'))
    ap.add_argument('--seal',required=True)
    args = ap.parse_args()
    run(args.root.resolve(),args.phase,args.seal)
