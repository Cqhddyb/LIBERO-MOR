"""Preserve the missed pilot deadline. No restart or replacement of a spent trial."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live431 as run
from live431 import p, h, HERE, canonical, digest, need, read, save, sha, source

PILOT = 'e74c14005aa17afaa7d00d3def312871d81a360d7dcbe433535364efd9145abc'
DELAY = 50_858_500
FAILURE = f'host missed confirmation 82: {DELAY} ns from due'
BOUND = HERE/'interruption.json'


def exact(folder, wanted):
    need(not folder.is_symlink() and {x.name for x in folder.iterdir()}==wanted and
         all(x.is_file() and not x.is_symlink() for x in folder.iterdir()), 'changed files in permanent key')


def verified(store,s,spec):
    folder = store/spec['job']['key']
    u = read(folder/'verified.json')
    files = {'input.bddl','issued.spent','applied.bin','verified.json','measured.json','replay.spent'}
    exact(folder,files|{f'{k}-{i}.bin' for k in ('packet','proposal') for i in range(len(u['trace']['rows']))})
    measured = read(folder/'measured.json')
    need(canonical(measured)==canonical({k:v for k,v in u.items() if k not in ('replay_ns','replayed')}) and
         read(folder/'replay.spent')==dict(commands=u['motion']['commands'],motion=u['replayed']),
         'wrong physical or replay receipt')
    run.private(folder,s,spec,measured)
    p.grade(s,spec,u)
    return u


def invalid(data,key):
    need(data['key']==key and data['state_count']==data['signal_count']==82 and data['type']=='ValueError' and
         data['error']==sha(FAILURE.encode()) and h.valid(data['states']), 'not the frozen invalid attempt')
    return dict(receipt=data,tick=82,from_due_ns=DELAY,valid=False,score=None,replay=False)


def partition(plan,units,bad):
    group = plan['batches']['pilot']
    first = [s['job']['key'] for s in group[:5]]
    need([u['key'] for u in units]==first and len(set(first))==5, 'incomplete or reordered closed prefix')
    return dict(initial=PILOT, guard=source(Path(__file__)), verified=[dict(key=u['key'],seal=digest(u)) for u in units],
                ineligible=invalid(bad,group[5]['job']['key']),
                unissued=[s['job']['key'] for s in group[6:]], held=[s['job']['key'] for s in plan['batches']['rest']])


def inventory(cat,plan,store,actor,log):
    ticket = p.authorize(plan,'pilot')
    root = store/('clock-'+PILOT)
    need(not store.is_relative_to(h.ROOT) and digest(ticket)==PILOT and read(root/'issued.spent')==ticket and
         not any((root/name).exists() for name in ('evidence.json','result.json','suffix.spent')) and
         not any((HERE/name).exists() for name in ('pilot.seal.json','pilot.json.gz','rest.release.json')),
         'wrong pilot, previous closure or suffix')
    run.frozen(plan,actor)
    group = plan['batches']['pilot']
    lines = log.read_text(encoding='utf8').splitlines()
    issued = [line for line in lines if line.startswith(('issued ','verified '))]
    seq = [f"{state} {r['job']['pair']} {r['job']['side']} {r['arm']}" for r in group
           for state in ('issued','verified')]
    need(issued==seq[:11] and 'ValueError: '+FAILURE in lines, 'log and permanent keys disagree')
    s, = h.pairs.select(cat,[p.PHASES['pilot']])
    units = [verified(store,s,r) for r in group[:5]]
    j = group[5]['job']
    loc = store/j['key']
    exact(loc,{'invalid.json','input.bddl','issued.spent'})
    need(read(loc/'issued.spent')==j['key'] and sha((loc/'input.bddl').read_bytes())==j['bddl'],'wrong failed trial')
    proof = partition(plan,units,read(loc/'invalid.json'))
    need(all(not (store/k).exists() and not (store/k).is_symlink() for k in proof['unissued']+proof['held']),
         'nonempty reserved key')
    return proof,root


def first_only(cat,plan,store,actor,proof,root):
    """Only the two original, never-issued Direct-stall keys; not a new batch of choices."""
    import vla_diag_pair_runtime as rt
    run.resources(store)
    need(proof==read(BOUND) and len(proof['unissued'])==2 and not (store/'STOP').exists(),'not the frozen break')
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    s, = h.pairs.select(cat,[p.PHASES['pilot']])
    save(root/'suffix.spent',proof)
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                initargs=(root,rt.sim.locked()))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as verifier:
        for spec,key in zip(plan['batches']['pilot'][6:],proof['unissued'],strict=True):
            j = spec['job']
            need(spec['arm']=='direct_stall' and j['key']==key and not (store/key).exists(),'not an empty key')
            run.resources(store)
            run.frozen(plan,actor)
            folder = rt.reserve(store,key)
            save(folder/'issued.spent',key)
            print('issued',j['pair'],j['side'],spec['arm'],flush=True)
            one,m = primary.submit(rt.once,plan['host'],run.measure,folder,s,spec,actor,plan).result()
            save(folder/'measured.json',m)
            run.private(folder,s,spec,m)
            token = dict(motion=digest(m['motion']),commands=m['motion']['commands'])
            run.resources(store)
            save(folder/'replay.spent',token)
            two,v = verifier.submit(rt.once,plan['host'],rt.replay,folder,s,j,token,20).result()
            need(one!=two, 'shared worker')
            save(folder/'verified.json',dict(m,**v))
            verified(store,s,spec)
            print('verified',j['pair'],j['side'],spec['arm'],flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--store',type=Path,required=True)
    cli.add_argument('--actor',type=Path,required=True)
    cli.add_argument('--log',type=Path,required=True)
    how = cli.add_mutually_exclusive_group(required=True)
    how.add_argument('--freeze',action='store_true')
    how.add_argument('--preflight',action='store_true')
    how.add_argument('--first-only',metavar='EXTERNAL_PIN')
    args = cli.parse_args()
    cat = h.catalog(args.archive)
    plan = p.locked(cat)
    store,actor = args.store.resolve(strict=True),args.actor.resolve(strict=True)
    proof,root = inventory(cat,plan,store,actor,args.log)
    if args.freeze:
        save(BOUND,proof)
    need(read(BOUND)==proof,'bad discontinuity record')
    print('verified',len(proof['verified']),'invalid',proof['ineligible']['tick'],'empty',len(proof['unissued']),
          'held',len(proof['held']),digest(proof))
    if args.first_only:
        need(args.first_only==digest(proof),'unsanctioned suffix')
        first_only(cat,plan,store,actor,proof,root)
