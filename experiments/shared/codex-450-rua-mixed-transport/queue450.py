"""Organizer-only exact frontier. Never retries an episode or a replay."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import sys
from time import monotonic, sleep

sys.path.insert(0,str(Path(__file__).resolve().parent))
import transport450 as study
from transport450 import HERE, ROOT, canonical, digest, host, lift, need, read, runtime, save, sha, source

RELEASE = '8b5b60d995099c916f20a4bfb1ab6e23b2dcb207794621b3d62be73aa60b053e'
FRONTIER = HERE/'frontier.json'
rt = runtime.rt


def empty(path):
    need(path.is_dir() and path.resolve(strict=True)==path and not any(path.iterdir()), 'not an empty original slot')


def initial(store,order,s):
    p = order['plans']['Q']
    job = p['jobs'][0]
    path = store/job['key']
    names = {'input.bddl','issued.spent','first.json','native.bin','applied.bin','measured.json',
             'replay.spent','verified.json'}
    need(path.resolve(strict=True)==path and {f.name for f in path.iterdir()}==names and
         all(f.is_file() and not f.is_symlink() for f in path.iterdir()), 'missing or extra receipt')
    u = read(path/'verified.json')
    raw = {k:v for k,v in u.items() if k!='attested'}
    raw['trace'] = {k:v for k,v in u['trace'].items() if k not in ('replayed','replay_ns')}
    need(read(path/'issued.spent')==job['key'] and read(path/'first.json')==u['first'] and
         read(path/'measured.json')==raw and read(path/'replay.spent')==runtime.token(s,u) and
         sha((path/'input.bddl').read_bytes())==job['bddl'],'changed original')
    host.audit(s,p['actor'],job,u)
    native, summary = study.expected(study.old.inputs(store)[0],'Q')
    need(summary==order['controls']['Q']['commands'][0] and (path/'native.bin').read_bytes()==native and
         (path/'applied.bin').read_bytes()==native[:7840] and sha(native[:7840])==u['trace']['commands'] and
         digest([host.bound(b) for b in u['trace']['blocks']])==summary['bound'], 'wrong physical prefix')
    return u


def check(cat,store,folder,order,mode):
    need(digest(order)==RELEASE and canonical(order)==canonical(study.design(cat,order['controls'])), 'study drift')
    need(not store.is_relative_to(ROOT) and not folder.is_relative_to(ROOT) and
         not any((x/'STOP').exists() for x in (store,folder)), 'wrong store or stop')
    s, = [x for x in cat['starts'] if x['id']==study.old.TARGET]
    study.public(cat,order,'C')
    media,controls = study.compile_controls(study.old.inputs(store))
    need(controls==order['controls'], 'altered controls')
    q, e = (order['plans'][m] for m in ('Q','E'))
    for m in ('Q','E'):
        paths = study.files(folder,m)
        runtime.base.files_ok(order['plans'][m],*paths)
        need(paths[-1].read_bytes()==media[m], 'asset changed')
    root = store/('batch-'+digest(q))
    need(root.resolve(strict=True)==root and read(root/'plan.json')==q and not (root/'STOP').exists() and
         read(store/('mixed-'+digest(q)+'.spent'))==order,'wrong Q batch')
    u = initial(store,order,s)
    front = dict(release=RELEASE,verified=digest(u),queue=source(Path(__file__)),
                 occupied=q['jobs'][0]['key'],empty=[j['key'] for j in q['jobs'][1:]],
                 unreserved=[j['key'] for j in e['jobs']])
    if mode=='Q':
        need(not any((root/k).exists() for k in ('queue.spent','evidence.json','report.json')) and
             not (HERE/'Q.json.gz').exists() and not (HERE/'Q.seal.json').exists(),'closed Q')
        for job in q['jobs'][1:]:
            empty(store/job['key'])
            need(not any((store/k).exists() or (store/k).is_symlink() for k in host.aliases(q['actor'],job)[1:]),
                 'occupied alias')
    else:
        need(read(root/'queue.spent')==digest(front),'missing handover')
        ev,r = study.public(cat,order,'Q')
        need(ev['units'][0]==u and study.private(cat,order,store,folder,'Q')==(ev,r),'unverified predecessor')
    need(not (store/('mixed-'+digest(e)+'.spent')).exists() and not (HERE/'E.json.gz').exists() and
         not (HERE/'E.seal.json').exists(), 'E already attempted')
    runtime.preflight(cat,e,digest(e),store,*study.files(folder,'E'))
    return front,([u] if mode=='Q' else []),s


def admit(store,root,folder,first):
    deadline = monotonic()+600
    passes = 0
    while True:
        need(sys.platform=='win32' and monotonic()<deadline and shutil.disk_usage(store).free>20*2**30 and
             not any((d/'STOP').exists() for d in (store,root,folder)), 'capacity timeout or stop')
        mem = (ctypes.c_uint64*8)()
        mem[0] = ctypes.sizeof(mem)
        need(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)), 'no capacity sample')
        passes = passes+1 if mem[2]/2**30 > (11 if first else 8.8) else 0
        if passes >= (3 if first else 1):
            runtime.physical.resources(store)
            return
        sleep(3)


def once(root, lane, pin, fn, *args):
    # Never keep the renderer resident during a no-render replay. No concurrent workers.
    tmp = rt.reserve(root,lane)
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                             initargs=(tmp,rt.sim.locked())) as pool:
        return pool.submit(runtime.invoke,pin,fn,*args).result(timeout=480 if fn is runtime.measure else 240)


def run(cat,store,folder,order,mode,front,units,s):
    p = order['plans'][mode]
    root = store/('batch-'+digest(p))
    files = study.files(folder,mode)
    for k,v in rt.sim.platform.environment(store).items():
        if os.environ.get(k)!=v:
            os.environ[k] = v
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    admit(store,root,folder,True)
    need(check(cat,store,folder,order,mode)==(front,units,s), 'frontier changed during wait')
    if mode=='E':
        save(store/('mixed-'+digest(p)+'.spent'),order)
        root = rt.reserve(store,'batch-'+digest(p))
        save(root/'plan.json',p)
        for job in p['jobs']:
            rt.reserve(store,job['key'])
    save(root/'queue.spent',digest(front))

    def guard():
        admit(store,root,folder,False)
        need(host.host_pin()==p['host'] and source(Path(__file__))==front['queue'] and
             read(root/'queue.spent')==digest(front) and digest(read(study.ORDER))==RELEASE and
             source(Path(study.__file__))==order['code'][0], 'source or permit drift')
        runtime.base.files_ok(p,*files)
        runtime.physical.resources(store)

    for job in p['jobs'][len(units):]:
        j = job['role']
        path = store/job['key']
        args = (path,s,job,p['actor'])
        guard()
        empty(path)
        save(path/'issued.spent',job['key'])
        print('issued',mode,j,flush=True)
        one,u = once(root,'measure-'+str(j),p['host'],runtime.measure,*args,*files[:2])
        save(path/'measured.json',u)
        guard()
        permit = runtime.token(s,u)
        save(path/'replay.spent',permit)
        two,back = once(root,'replay-'+str(j),p['host'],runtime.replay,*args,permit)
        need(one!=two,'ambiguous process identity')
        u['attested'] = back.pop('attested')
        u['trace'].update(back)
        host.audit(s,p['actor'],job,u)
        save(path/'verified.json',u)
        units.append(u)
        print('verified',mode,j,flush=True)
    ev = dict(plan=digest(p),units=units)
    result = study.report(cat,order,mode,ev)
    need(digest(initial(store,order,s))==front['verified'],'old proof changed')
    save(root/'evidence.json',ev)
    save(root/'report.json',result)
    print('closed',mode,digest(ev),digest(result),flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('op', choices=('snapshot','preflight','issue'))
    cli.add_argument('--mode',choices=('Q','E'),required=True)
    cli.add_argument('--store',type=Path,required=True)
    cli.add_argument('--folder',type=Path,required=True)
    cli.add_argument('--pin')
    a = cli.parse_args()
    store,folder = a.store.resolve(strict=True),a.folder.resolve(strict=True)
    cat,order = lift.catalog(),read(study.ORDER)
    front,units,s = check(cat,store,folder,order,a.mode)
    if a.op=='snapshot':
        need(a.mode=='Q','only after first item')
        save(FRONTIER,front)
    else:
        need(front==read(FRONTIER) and a.pin==digest(front), 'wrong frontier or pin')
    print('frontier',digest(front),'next',a.mode,len(units),flush=True)
    if a.op=='issue':
        run(cat,store,folder,order,a.mode,front,units,s)


if __name__=='__main__':
    main()
