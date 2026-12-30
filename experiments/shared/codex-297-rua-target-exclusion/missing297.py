"""Audit incomplete coverage without re-issuing an attempted start or changing the visibility floor."""
import argparse
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from plan297 import HERE, need, pin, read, write, subset, bank, pair, scene, sha

STOP = '08b7d84c17d74249558ce44cbf232ae2913f116e30f258ab0d68fafeab03bc21'
PENDING = 'd96caae245e424811753312e9ed786883451904ebd560a6f94d010e9110542e5'


def valid(job,row):
    need(job['key']==row['key'] and row['reads']==1 and row['advanced_us']==0,'bad view binding')
    for key in ('sensor','settle','end','trace'):
        need(len(bytes.fromhex(row[key]))==32 and len(set(row[key]))>1,'digest')
    need(set(row['hits'])==set(scene(job).objects) and all(type(n) is int and n>=0 for n in row['hits'].values())
         and sum(row['hits'].values())<=9216,'hits')
    need(row['sides']==dict(zip(pair(job),('negative','positive')[::1-2*job['layout']],strict=True)),'side')
    return min(row['hits'][n] for n in pair(job))>=12


def original():
    jobs = subset('test')
    stop = read(HERE/'visibility-stop.json')
    need(pin(stop)==STOP and stop['not_started']==[j['key'] for j in jobs[17:]] and pin(jobs[17:])==PENDING,
         'changed stop or order')
    need([valid(j,v) for j,v in zip(jobs[:17],stop['rows'],strict=True)]==[i!=5 for i in range(17)],'reclassification')
    return jobs,stop['rows']


def sheet(rows):
    jobs,prior = original()
    need(len(rows)==48 and rows[:17]==prior,'replaced observations')
    train = read(HERE/'train-views.json')
    for k in ('trace','key','end','sensor'):
        need(len({v[k] for v in train+rows})==64,'duplicate '+k)
    flags = [valid(j,r) for j,r in zip(jobs,rows,strict=True)]
    return dict(rows=rows,eligible=flags,planned=48,accepted=sum(flags),rejected=flags.count(False),
                complete_validation_score=None,order=pin(jobs),previous=STOP)


COVERAGE = '8aa7985bccd4d42ad109b8862bb48d355fcf8e933b0919fbaa3bc23cd5e6e66b'


def accepted():
    doc = read(HERE/'coverage.json')
    need(pin(doc)==COVERAGE and doc==sheet(doc['rows']),'different eligibility')
    a = [(j,r) for j,r,ok in zip(subset('test'),doc['rows'],doc['eligible'],strict=True) if ok]
    jobs,views = map(list,zip(*a))
    need(len(jobs)==45 and pin(jobs)=='3b6f8dc1a1458c25a55022bbfb88f040fc06911813e3628ed89c37a7874813d1',
         'unapproved subset')
    return jobs,views


def private_check(root,jobs,rows):
    import capture297 as c
    for job,row in zip(jobs,rows,strict=True):
        f = root/job['key']
        detail = read(f/'settle.json')
        need(read(f/'issued.json')==job and read(f/'view.json')==row and c.reset.passed(detail)
             and row['settle']==pin(detail) and all(detail[k]==row[k] for k in ('end','trace')) and
             sha((f/'task.bddl').read_bytes())==job['host'],'unverified start')
        if valid(job,row):
            c.check(job,row)
            raw = (f/'depth.f32').read_bytes()
            need(len(raw)==96*96*4 and sha(raw)==row['sensor'],'missing depth')
        else:
            need(not (f/'depth.f32').exists(),'ineligible query retained')
            try:
                c.check(job,row)
            except ValueError as ex:
                need(str(ex)=='not jointly visible','unexpected problem')
            else:
                raise ValueError('inconsistent visibility')


def certify(root):
    jobs,prior = original()
    need(read(root/'test_rest'/'order.json')==jobs[1:] and not (root/'test_rest'/'complete.json').exists(),
         'original order not interrupted')
    need({d.name for d in root.iterdir() if d.is_dir() and len(d.name)==64}==
         {j['key'] for j in subset('train')+jobs[:17]},'unexpected start')
    private_check(root,jobs[:17],prior)
    need(not (root/'visibility-audit').exists() and not any((root/j['key']).exists() for j in jobs[17:]),
         'order already used')
    return jobs[17:]


def one(args):
    import capture297 as c
    root,job = args
    try:
        return c.one(args)
    except ValueError as ex:
        if str(ex)!='not jointly visible':
            raise
        row = read(root/job['key']/'view.json')
        need(not valid(job,row),'ambiguous issue')
        return row  # retain the refusal, never ask the selector or execute either branch


def remaining(root,order):
    import capture297 as c
    pending = certify(root)
    need(pin(pending)==order==PENDING,'changed order')
    folder = root/'visibility-audit'
    folder.mkdir()
    need(c.reset.configure(folder)==c.p.STACK,'simulator')
    write(folder/'order.json',pending)
    with c.ProcessPoolExecutor(max_workers=4,mp_context=c.mp.get_context('spawn')) as pool:
        extra = list(pool.map(one,[(root,j) for j in pending]))
    jobs,prior = original()
    private_check(root,jobs,prior+extra)
    doc = sheet(prior+extra)
    write(folder/'complete.json',doc)
    print('SEALED',pin(doc),doc['accepted'],doc['rejected'])


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    ap.add_argument('--order',help='without this argument: read-only preflight')
    args = ap.parse_args()
    if args.order:
        remaining(args.root.resolve(),args.order)
    else:
        print('NOT ISSUED',pin(certify(args.root.resolve())))
