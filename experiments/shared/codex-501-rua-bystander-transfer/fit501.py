"""Supervise a named or anonymous bystander with the same image and selected-slot labels.

The fit worker is invoked once per model. Verification uses the public Gram matrix,
not a second fit. No simulator or validation image is needed to score training.
"""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns

sys.path.insert(0,str(Path(__file__).resolve().parent))
import views501 as v
from views501 import HERE, ROOT, canonical, digest, need, read, save, sha, source, task, valid
import vla_diag_rua_role_router as learner

WORKER = Path(learner.__file__)
VIEWS = '38a7ffcf14d3a39391b0d408827798b220848c56ec77bcc447e04cafd70d3992'
IDS = ('XB','XU','YB','YU')  # First letter: supervised target pool, not test pool.


def design():
    p = v.locked()
    doc = read(HERE/'views.json')
    need(v.verify(p,doc)==VIEWS,'changed source images')
    assets = {x.relative_to(ROOT).as_posix():source(x) for x in [Path(__file__),WORKER,HERE/'views501.py']}
    training = {}
    for name in IDS:
        j = int(name[0]=='Y')
        rows = []
        for q,z in zip(p['rows'],doc['views'],strict=True):
            a,b = [task.atlas.label(n) for n in q['pair']]
            rows.append([[a,b][j],[b,a][j] if name[1]=='B' else None,z['sign']*(1-2*j)])
        need(len(learner.groups(rows))==(5 if name[1]=='B' else 3),'bad vocabulary')
        training[name] = dict(labels=rows,key=digest(['role-router-v1',VIEWS,rows]))
    need(len({q['key'] for q in training.values()})==4,'confounded model inputs')
    return dict(sources=assets,collection=digest(p),views=VIEWS,actors=training)


def locked():
    d = design()
    need(d==read(HERE/'fit.plan.json'),'training drift')
    return d


def permit(d):
    return dict(phase='fit-only',plan=digest(d),keys=[d['actors'][k]['key'] for k in IDS])


def group(rows,name):
    # Deliberately independent of the worker's group constructor.
    entries = []
    for i,(a,b,side) in enumerate(rows):
        if name==a or name=='*':
            entries.append((i,side))
        elif name==b:
            entries.append((i,-side))
    return entries or group(rows,'*')


def score(rows,gram,cross,name):
    g = group(rows,name)
    num = sum(y*(len(g)*cross[i]-sum(gram[k][i] for k,_ in g)) for i,y in g)
    return dict(margin=num,side=1 if num>0 else -1)


def gram_row(x):
    need(type(x) is list and len(x)==32 and all(type(u) is int and 0<=u<=learner.SIZE*255**2 for u in x),
         'invalid RGB dot products')


def validation(d,doc):
    need(set(doc)=={'release','gram','models'} and doc['release']==digest(permit(d)) and
         set(doc['models'])==set(IDS),'invalid fit receipt')
    mat = doc['gram']
    need(type(mat) is list and len(mat)==32,'training cardinality')
    for line in mat:
        gram_row(line)
    need(all(mat[i][j]==mat[j][i] and mat[i][i]+mat[j][j]>2*mat[i][j] and
             mat[i][j]**2<=mat[i][i]*mat[j][j] for i in range(32) for j in range(i)), 'invalid Gram matrix')
    counts = {}
    equal = {}
    for name in IDS:
        rows = d['actors'][name]['labels']
        model = doc['models'][name]
        data = model['heads']
        vocab = {z for a,b,_ in rows for z in (a,b,'*') if z is not None}
        need(set(model)=={'heads','sha256','labels','worker_ns'} and set(data)==vocab and
             model['labels']==digest(rows) and valid(model['sha256']) and type(model['worker_ns']) is int and
             0<model['worker_ns']<120_000_000_000,'bad fit metadata')
        for word in vocab:
            g = group(rows,word)
            bias,weight = data[word]
            need(type(bias) is int and bias==-sum(s*mat[i][k] for i,s in g for k,_ in g) and valid(weight),
                 'incorrect learned intercept')
            if word!='*':
                need(word not in equal or equal[word]==data[word],'inverted and positive heads differ')
                equal[word] = data[word]
        target = sum(score(rows,mat,mat[i],a)['side']==s for i,(a,b,s) in enumerate(rows))
        protected = sum(score(rows,mat,mat[i],b)['side']==-s for i,(a,b,s) in enumerate(rows)) if name[1]=='B' else None
        counts[name] = dict(target=target,protected=protected)
    need(len(equal)==4 and len({doc['models'][name]['sha256'] for name in IDS})==4,'collapsed fit receipts')
    for pool in ('X','Y'):
        b,u = [doc['models'][pool+k]['heads'] for k in ('B','U')]
        need(all(b[k]==u[k] for k in u),'shared heads changed')
    return dict(counts=counts,training_gate=all(c['target']>=24 for c in counts.values()),
                identical_named_heads=len(equal),fit=digest(doc))


def check(d):
    doc = read(HERE/'fit.json')
    rep = validation(d,doc)
    need(rep==read(HERE/'fit.seal.json'),'fit seal mismatch')
    return doc,rep


def subenv():
    allowed = ('SYSTEMROOT','WINDIR','COMSPEC','PATH','TEMP','TMP','LANG','LOCALAPPDATA','USERPROFILE','HOME')
    return dict({k:os.environ[k] for k in allowed if k in os.environ},CUDA_VISIBLE_DEVICES='',
                OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')


def command(mode):
    return [sys.executable,'-B','-I',str(WORKER),mode]


def matrix(images):
    import numpy as np
    x = np.frombuffer(b''.join(images),np.uint8).reshape(32,learner.SIZE).astype(np.int64)
    return (x @ x.T).tolist()


def verify_binary(raw,rec):
    # Check every byte including the end of the private model; do not recompute coefficients.
    header = learner.encode(rec['heads'])
    need(sha(raw)==rec['sha256'] and raw.startswith(header),'wrong model')
    width = learner.SIZE*4
    body = memoryview(raw)[len(header):]
    need(len(body)==len(rec['heads'])*width and all(sha(body[i*width:(i+1)*width])==v[1]
        for i,(name,v) in enumerate(sorted(rec['heads'].items()))),'weight commitment')


def originals(d,doc,roots):
    t = permit(d)
    root = roots[0]/('batch-'+digest(t))
    need(read(root/'issued.spent')==t and read(root/'result.json')==doc and
         read(root/'closed')==validation(d,doc), 'unclosed fit')
    for name in IDS:
        a = d['actors'][name]
        path = roots[0]/a['key']
        need([r for r in roots if os.path.lexists(r/a['key'])]==roots[:1] and path.resolve(strict=True)==path and
             read(path/'issued.spent')==a and read(path/'receipt.json')==doc['models'][name],'wrong actor')
        verify_binary((path/'private.model').read_bytes(),doc['models'][name])


def preflight(d,roots):
    root = roots[0]/('batch-'+digest(permit(d)))
    v.guard(roots[0],root)
    need(not any(os.path.lexists(r/k) for r in roots for k in [root.name,'STOP',*permit(d)['keys']]) and
         not any(os.path.lexists(HERE/k) for k in ('fit.json','fit.seal.json')),'occupied fit')
    need(len(list(v.originals(v.locked(),roots,read(HERE/'views.json'))))==32,'missing training sources')
    return root


def fit(d,roots):
    import vla_diag_pair_runtime as rt
    store,root = roots[0],preflight(d,roots)
    v.ready(roots,root)
    need(locked()==d and preflight(d,roots)==root and v.capacity()>9,'drift')
    rt.reserve(store,root.name)
    save(root/'issued.spent',permit(d))
    images = list(v.originals(v.locked(),roots,read(HERE/'views.json')))
    doc = dict(release=digest(permit(d)),gram=matrix(images),models={})
    named = {}
    for name in IDS:
        v.guard(store,root)
        a = d['actors'][name]
        need(all(source(ROOT/k)==p for k,p in d['sources'].items()) and not any(os.path.lexists(r/k)
             for r in roots for k in ('STOP',a['key'])) and v.capacity()>9,'unavailable model')
        folder = rt.reserve(store,a['key'])
        save(folder/'issued.spent',a)
        buf = learner.encode(a['labels'])+b''.join(images)
        with TemporaryDirectory() as cwd:
            start = perf_counter_ns()
            raw = sp.run(command('fit'),cwd=cwd,env=subenv(),input=buf,stdout=sp.PIPE,check=True,timeout=120).stdout
            elapsed = perf_counter_ns()-start
        v.skill.put(folder/'private.model',raw)
        meta = json.loads(raw.split(b'\n',1)[0])
        rec = dict(heads=meta,sha256=sha(raw),labels=digest(a['labels']),worker_ns=elapsed)
        verify_binary(raw,rec)
        for i,k in enumerate(sorted(meta)):
            if k!='*':
                at = len(learner.encode(meta))+i*learner.SIZE*4
                blob = raw[at:at+learner.SIZE*4]
                need(named.setdefault(k,blob)==blob,'head bytes differ')
        save(folder/'receipt.json',rec)
        doc['models'][name] = rec
        print('fitted',name,flush=True)
    v.guard(store,root)
    report = validation(d,doc)
    save(root/'result.json',doc)
    save(root/'closed',report)
    print('closed',digest(doc))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=('freeze','preflight','issue','publish','check'))
    cli.add_argument('--roots',type=Path)
    cli.add_argument('--pin')
    args = cli.parse_args()
    if args.action=='check':
        print(canonical(check(locked())[1]))
    else:
        roots = v.inventory(args.roots)
        if args.action=='freeze':
            d = design()
            preflight(d,roots)
            save(HERE/'fit.plan.json',d)
            save(HERE/'fit.release.json',permit(d))
        d = locked()
        t = permit(d)
        need(t==read(HERE/'fit.release.json'),'grant mismatch')
        if args.action!='publish':
            preflight(d,roots)
        if args.action in ('issue','publish'):
            need(args.pin==digest(t),'wrong pin')
            if args.action=='issue':
                fit(d,roots)
            else:
                doc = read(roots[0]/('batch-'+digest(t))/'result.json')
                originals(d,doc,roots)
                save(HERE/'fit.json',doc)
                save(HERE/'fit.seal.json',validation(d,doc))
                print(canonical(check(d)[1]))
        print('plan',digest(d),'permit',digest(t))
