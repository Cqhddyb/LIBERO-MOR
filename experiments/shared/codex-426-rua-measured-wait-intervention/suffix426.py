"""Inventory a single physical interruption. Never rerun a measurement or a replay."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import run426 as runner
from run426 import HERE,canonical,d,digest,need,read,save,sha,source,valid

TICKET = '10fd448c51e2c65db10d23a638db30df7838d8ae65c6a38aa3a1c99bcb9e8af5'
CLOSED = 33
RESUME = HERE/'interruption.json'
BASE = {'input.bddl','applied.bin','issued.spent','measured.json'}
COMPLETE = BASE|{'replay.spent','verified.json'}


def check_files(folder, required):
    need(folder.is_dir() and not folder.is_symlink() and {p.name for p in folder.iterdir()}==required
         and all(p.is_file() and not p.is_symlink() for p in folder.iterdir()), 'wrong state of permanent key')


def measured(folder,j,ref,raw):
    m = read(folder/'measured.json')
    u = m['motion']
    need(read(folder/'issued.spent')==folder.name==j['key'] and
         sha((folder/'input.bddl').read_bytes())==ref['job']['bddl'] and
         (folder/'applied.bin').read_bytes()==raw and sha(raw)==j['commands'] and
         set(m)=={'wall_ns','motion'} and type(m['wall_ns']) is int and 0<m['wall_ns']<ref['start']['wall_limit_ns']
         and set(u)=={'key','signals','commands','raw','states','delivered','start','sim_us'}
         and u['key']==j['key'] and u['commands']==j['commands'] and valid(u['states']) and valid(u['raw'])
         and type(u['sim_us']) is int and u['sim_us']==14_000_000 and u['start']==digest(ref['start']['screen']['start'])
         and len(u['signals'])==280 and canonical(u['signals'][:160])==canonical(ref['record']['signals'][:160])
         and u['delivered']==[sha(raw[i:i+560]) for i in range(0,len(raw),560)]
         and u['delivered'][:8]==[b['applied'] for b in ref['trace']['blocks'][:8]],'invalid first measurement')
    return m,dict(commands=j['commands'],motion=digest(u))


def commitment(plan,units,first):
    seq = plan['phases']['rest']
    need(len(seq)==48 and len(units)==CLOSED and
         [u['motion']['key'] for u in units]+[first['motion']['key']]==[j['key'] for j in seq[:CLOSED+1]] and
         len({j['key'] for j in seq})==48,'wrong partition')
    return dict(original=TICKET,source=source(Path(__file__)),verified=[digest(u) for u in units],
                replay_only=dict(key=seq[CLOSED]['key'],measured=digest(first)),
                unissued=[j['key'] for j in seq[CLOSED+1:]])


def verify_split(plan,units):
    first = {k:units[CLOSED][k] for k in ('motion','wall_ns')}
    need(len(units)==48 and [u['motion']['key'] for u in units]==[j['key'] for j in plan['phases']['rest']] and
         read(RESUME)==commitment(plan,units[:CLOSED],first),'changed original receipts or sequence')


def inventory(plan,refs,store):
    runner.resources(store)
    ticket = runner.release(plan,'rest')
    root = store/('delay-'+TICKET)
    need(digest(ticket)==TICKET and ticket==read(HERE/'rest.release.json')==read(root/'issued.spent') and
         not any((root/f).exists() for f in ('evidence.json','result.json','suffix.spent')) and
         not any((HERE/f).exists() for f in ('rest.seal.json','rest.json.gz')) and d.private(refs,store)==plan,
         'prior closure, issuance or tape mismatch')
    seq,units = plan['phases']['rest'],[]
    d.fresh(store,refs,seq[CLOSED+1:])
    for i,j in enumerate(seq[:CLOSED+1]):
        folder = store/j['key']
        check_files(folder, COMPLETE if i<CLOSED else BASE)
        ref = refs[j['source']]
        m,expected = measured(folder,j,ref,d.shift(d.tape(store,ref),j['ticks']))
        if i<CLOSED:
            unit = read(folder/'verified.json')
            need(read(folder/'replay.spent')==expected and canonical(m)==canonical({k:unit[k] for k in m}),
                 'prefix mismatch')
            runner.receipts(j,ref,unit)
            units.append(unit)
    return commitment(plan,units,m),units,root


def suffix(plan,refs,store,proof,units,root):
    import vla_diag_pair_runtime as rt
    need(proof==read(RESUME) and len(units)==CLOSED,'unregistered interruption')
    os.environ.update(rt.sim.platform.environment(store))
    for name in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(name,None)
    rt.sim.profile()
    runner.resources(store)
    save(root/'suffix.spent',proof)
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                initargs=(root,rt.sim.locked()))
    with ProcessPoolExecutor(**opts) as main, ProcessPoolExecutor(**opts) as replay:
        for i,j in enumerate(plan['phases']['rest'][CLOSED:],CLOSED):
            runner.resources(store)
            need(digest(runner.release(plan,'rest'))==TICKET and source(Path(__file__))==proof['source'],'source drift')
            ref = refs[j['source']]
            folder = store/j['key']
            job = dict(ref['job'],key=j['key'])
            args = (folder,ref['start'],job)
            raw = d.shift(d.tape(store,ref),j['ticks'])
            need(sha(raw)==j['commands'],'changed original')
            first = None
            if i>CLOSED:
                need(j['key']==proof['unissued'][i-CLOSED-1],'not in untouched suffix')
                rt.reserve(store,j['key'])
                save(folder/'issued.spent',j['key'])
                first,record = main.submit(rt.once,plan['host'],runner.actual,*args,raw).result()
                save(folder/'measured.json',record)
            check_files(folder,BASE)
            m,expected = measured(folder,j,ref,raw)
            if i==CLOSED:
                need(proof['replay_only']==dict(key=j['key'],measured=digest(m)),'not the archived measurement')
            runner.resources(store)
            save(folder/'replay.spent',expected)
            second,confirmed = replay.submit(rt.once,plan['host'],rt.replay,*args,expected,20).result()
            need(second!=first,'shared worker')
            unit = dict(m,**confirmed)
            runner.receipts(j,ref,unit)
            save(folder/'verified.json',unit)
            units.append(unit)
            print('verified',i+1,'replay-only' if i==CLOSED else 'first-and-replay',flush=True)
    verify_split(plan,units)
    ev = dict(ticket=TICKET,units=units)
    report = runner.assess(plan,'rest',refs,ev)
    save(root/'evidence.json',ev)
    save(root/'result.json',report)
    print('closed',len(units),digest(ev))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('--store',type=Path)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument('--inventory',action='store_true')
    action.add_argument('--freeze',action='store_true')
    action.add_argument('--first-only',metavar='PROOF')
    action.add_argument('--verify',action='store_true')
    args = cli.parse_args()
    refs = d.sources(args.archive)
    plan = d.opened(refs)
    runner.check(plan,'pilot',refs)
    if args.verify:
        import gzip,json
        runner.check(plan,'rest',refs)
        verify_split(plan,json.loads(gzip.decompress((HERE/'rest.json.gz').read_bytes()))['units'])
        print('verified archived first measurements and complete partition',digest(read(RESUME)))
    else:
        store = args.store.resolve(strict=True)
        proof,units,root = inventory(plan,refs,store)
        if args.freeze:
            save(RESUME,proof)
        print('closed prefix / replay only / untouched',len(units),1,len(proof['unissued']),digest(proof),flush=True)
        if args.first_only:
            need(args.first_only==digest(proof),'not the registered inventory')
            suffix(plan,refs,store,proof,units,root)
