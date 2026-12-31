"""No language or geometry in the sensor process. Preserve all distances before outcome joins."""
import argparse
from contextlib import contextmanager
import gzip
import json
import os
from pathlib import Path
import subprocess as sp
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read381 as dev
import pixels381 as px
from read381 import HERE, ROOT, encode, need, pin, read, save, sha, valid, ref

BASELINE = '3405cfe3585a6b9e01e585539a8c0a81b8fa8c10c79e973a0adf92178d56f97e'
WORKER = HERE/'pixels381.py'


def development():
    docs,stats = dev.collect()
    items = []
    for d in docs:
        i = d['index']
        if not d['arms']:
            continue
        for a,r in zip(dev.group(i)['arms'],d['arms'],strict=True):
            items.append(dict(index=i,role=a['role'],event=a['event'],key=a['key'],images=r['images'],
                              expect=ref.task.condition(a['event'],a['role'])=='target'))
    need(len(items)==stats['examples'] and all(set(stats['counts'][b])==set(dev.ROLE_TARGETS[b]) for b in (0,1)),
         'lost target coverage')
    items.sort(key=lambda x:x['key'])
    for j in (0,1):
        labels = [x['expect'] for x in items if x['role']==j]
        need(len(labels)*2==len(items) and 3*sum(labels)==len(labels),'unequal training budget')
    return items,stats


def test_inputs():
    # Public input and identity commitments only. No action, outcome, intervention
    # flag or semantic token is sent with a frame. Join outcomes in a later step.
    out = []
    for phase in ref.PHASES:
        doc = read(ref.HERE/(phase+'.json.gz'))
        for d in doc['records']:
            i = d['index']
            for a,r in zip(ref.group(i)['arms'],d['arms'],strict=True):
                if a['tool']!='keep':
                    continue
                need(r['key']==a['key'],'wrong identity')
                out.append(dict(index=i,role=a['role'],event=a['event'],key=a['key'],images=r['images']))
    need(len(out)==len({pin(x['images']) for x in out})==len({x['key'] for x in out})==48,'wrong query panel')
    return sorted(out,key=lambda x:pin(x['images']))


def schedule():
    need(pin(ref.collect())==BASELINE,'changed reference controls')
    items,stats = development()
    queries = test_inputs()
    need(not {pin(x['images']) for x in queries}.intersection(pin(x['images']) for x in items) and
         not {x['key'] for x in queries}.intersection(x['key'] for x in items),'development overlap')
    return dict(version='midreach-no-text-fit-v1',development=pin(stats),reference=BASELINE,
                dev_plan=dev.lock(),test_plan=ref.lock(),source=sha(Path(__file__).read_bytes().replace(b'\r\n',b'\n')),
                training=items,test=queries,views=list(px.VIEWS),rule='all-minima-strict-majority')


def locked():
    p = schedule()
    need(encode(p)==encode(read(HERE/'distances-plan.json')),'source or panel drift')
    return p


def bank_check(p,fit):
    need(set(fit)=={'pairs','bank','features'} and fit['pairs']==[x['images'] for x in p['training']] and
         len(fit['features'])==len(fit['pairs']) and all(valid(v) for v in fit['features']) and valid(fit['bank']),
         'wrong development pixels, order or features')


def compute(p,results):
    # The evaluator performs separate nearest-neighbor votes for A and B. No choice
    # between these banks is made from the test labels in the worker.
    n = len(p['training'])
    before,decisions = {},[]
    need(type(results) is list and len(results)==len(p['test']),'missing response')
    for x,r in zip(p['test'],results,strict=True):
        need(set(r)=={'pair','features','distances'} and r['pair']==x['images'] and valid(r['features']) and
             type(r['distances']) is list and len(r['distances'])==len(px.VIEWS),'wrong input or view count')
        need(before.setdefault(x['images'][0],r['distances'][0])==r['distances'][0],
             'pre-intervention distances changed with future')
        per = []
        for view,d in zip(px.VIEWS,r['distances'],strict=True):
            need(type(d) is list and len(d)==n,'missing neighbor distance')
            for j in (0,1):
                ix = [i for i,a in enumerate(p['training']) if a['role']==j]
                vote = px.nearest([d[i] for i in ix],[p['training'][i]['expect'] for i in ix])
                vote['nearest'] = [ix[i] for i in vote['nearest']]
                per.append(dict(view=view,bank=j,**vote))
        decisions.append(dict(key=x['key'],votes=per))
    return decisions


def verify_fit(p):
    doc = read(HERE/'bank.json')
    need(set(doc)=={'plan','fit'} and doc['plan']==pin(p),'foreign bank')
    bank_check(p,doc['fit'])
    return doc


def verify():
    p = locked()
    doc = read(HERE/'distances.json.gz')
    need(set(doc)=={'bank','results','choices'} and doc['bank']==pin(verify_fit(p)) and
         encode(doc['choices'])==encode(compute(p,doc['results'])),'wrong bank or choices')
    return p,doc


def order(phase):
    p = locked()
    need(phase in ('development','test'),'wrong phase')
    return p,dict(phase=phase,plan=pin(p),fit=None if phase=='development' else pin(verify_fit(p)))


def image_pair(base,x,training):
    origin = dev if training else ref
    phase, = [k for k,ids in origin.PHASES.items() if x['index'] in ids]
    study = '381' if training else '378'
    key = x['key']
    folder = base/f'MOR-{study}-{phase}-{origin.lock()[:12]}'/str(x['index'])/key
    need(read(folder/'issued.spent')==read(folder/'replay.spent')==key,'no prior evidence')
    frames = [(folder/f'f{i}.rgb').read_bytes() for i in (0,1)]
    need(all(len(b)==px.SIZE for b in frames) and list(map(sha,frames))==x['images'],'wrong frame content')
    return b''.join(frames)


@contextmanager
def child(folder):
    need(sys.flags.isolated and sys.flags.dont_write_bytecode and sys.version.split()[0]=='3.10.22',
         'isolated 3.10.22 required')
    env = dict(os.environ,CUDA_VISIBLE_DEVICES='',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1')
    for k in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','PYOPENGL_PLATFORM'):
        env.pop(k,None)
    worker = sp.Popen([sys.executable,'-I','-B',str(WORKER)],cwd=folder,env=env,stdin=sp.PIPE,stdout=sp.PIPE,
                      creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
    try:
        yield worker
        worker.stdin.close()
        need(worker.wait(timeout=20)==0 and not worker.stdout.read(1),'unclean pixel worker exit')
    finally:
        if worker.poll() is None:
            worker.kill()
            worker.wait(timeout=10)
        worker.stdout.close()
        if not worker.stdin.closed:
            worker.stdin.close()


def receive(worker):
    line = worker.stdout.readline(65537)
    response = json.loads(line)
    need(len(line)<=65536 and line==encode(response)+b'\n','malformed pixel reply')
    return response


def dispatch(base,phase):
    p,grant = order(phase)
    target = HERE/('bank.json' if phase=='development' else 'distances.json.gz')
    need(base.is_dir() and not base.is_relative_to(ROOT) and grant==read(HERE/'distance-release.json') and
         not target.exists() and not (HERE/'distances.json.gz').exists(),'closed or missing approval')
    folder = base/f'MOR-381-views-{phase}-{pin(p)[:12]}'
    folder.mkdir(exist_ok=False)
    save(folder/'spent.json',grant)
    with child(folder) as worker:
        worker.stdin.write(len(p['training']).to_bytes(2,'little'))
        for x in p['training']:
            worker.stdin.write(image_pair(base,x,True))
        worker.stdin.flush()
        fit = receive(worker)
        bank_check(p,fit)
        save(folder/'fit.json',fit)
        if phase=='test':
            need(encode(fit)==encode(verify_fit(p)['fit']),'bank changed before queries')
            results = []
            for x in p['test']:
                need(not (folder/'STOP').exists() and grant==read(HERE/'distance-release.json'),'halt')
                save(folder/(x['key']+'.spent'),x['images'])
                worker.stdin.write(b'Q'+image_pair(base,x,False))
                worker.stdin.flush()
                r = receive(worker)
                need(r['pair']==x['images'],'misrouted camera frame')
                save(folder/(x['key']+'.receipt'),r)
                results.append(r)
    need(encode((p,grant))==encode(order(phase)) and read(HERE/'distance-release.json')==grant,'final drift')
    if phase=='development':
        save(target,dict(plan=pin(p),fit=fit))
        print('bank',pin(verify_fit(p)),len(fit['pairs']))
    else:
        doc = dict(bank=grant['fit'],results=results,choices=compute(p,results))
        with target.open('xb') as dst:
            dst.write(gzip.compress(encode(doc)+b'\n',mtime=0))
        print('distances',pin(verify()[1]),len(results))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_mutually_exclusive_group(required=True)
    cmd.add_argument('--freeze',action='store_true')
    cmd.add_argument('--release',choices=('development','test'))
    cmd.add_argument('--dispatch',choices=('development','test'))
    cmd.add_argument('--verify',action='store_true')
    cmd.add_argument('--bank',action='store_true')
    parser.add_argument('--base',type=Path)
    args = parser.parse_args()
    need(bool(args.dispatch)==bool(args.base),'--base required only for private dispatch')
    if args.freeze:
        save(HERE/'distances-plan.json',schedule())
        print('plan',pin(locked()))
    elif args.release:
        _,g = order(args.release)
        need(not (HERE/'distances.json.gz').exists() and
             (args.release=='test' or not (HERE/'bank.json').exists()),'closed')
        save(HERE/'distance-release.json',g)
        print('permission',pin(g))
    elif args.dispatch:
        dispatch(args.base.resolve(strict=True),args.dispatch)
    elif args.bank:
        print('bank',pin(verify_fit(locked())))
    else:
        p,d = verify()
        print(pin(d),len(d['choices']))
