"""Single-use, no-render experiment for unobserved initial grants only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import perf_counter_ns as now

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read377 import HERE,a,card,enc,file_sha,lock,missing,need,permit,pin,read,report,save,sha,verify,verify_forced
import run374 as host


def originals(base, plan, lookup):
    """Only the frozen motor data and endpoint outputs. No pixels or commissioning tapes."""
    need(base.is_absolute() and base.is_dir() and not base.is_relative_to(a.training.ROOT), 'bad private root')
    trained = a.training.inspect()
    directory = a.training.directory(base,a.training.lock())
    bank = (directory/'motor.bin').read_bytes()
    need(sha(bank)==trained['motor'] and a.mixtures(bank)==a.sealed(), 'different bank or splice table')
    proposals = {}
    for cell in plan['cells']:
        i,j,req = cell['index'],cell['role'],cell['request']
        name, = [name for name, ids in a.PHASES.items() if i in ids]
        root = base/('MOR-374-'+name+'-'+plan['trial_plan'][:12])
        for mode in a.MODES:
            row = lookup[req,mode]
            key = row['motion']['key']
            folder = root/key
            need(read(folder/'issued.spent')==read(folder/'replay.spent')==key==a.key(i,j,mode), 'wrong original')
            tapes = [(folder/(k+'.bin')).read_bytes() for k in ('upper','lower')]
            actual = (folder/'step.bin').read_bytes()
            _,heads = a.policy.select(bank,row['x'])
            matched = [heads[h*a.f.SPAN:(h+1)*a.f.SPAN] for h in range(16)]
            offers,delta = card.inspect_actions(row['owners'],tapes,actual)
            need(all(tape in matched for tape in tapes) and sha(actual)==row['motion']['commands'] and
                 offers==row['offers']==cell['offers'] and delta==row['delta'], 'unmatched private actions')
            need(proposals.setdefault(req,tapes)==tapes, 'arm-dependent proposals')
        if cell['source']=='missing':
            cut = cell['back']*28
            need(sha(tapes[1][:cut]+tapes[0][cut:])==cell['expected'], 'unexpected seam')
    return proposals


def control(folder,cell,tapes):
    k,i,j = cell['key'],cell['index'],cell['role']
    need(cell['source']=='missing' and folder.name==read(folder/'issued.spent')==k, 'not a missing branch')
    start = a.initial(i,j)['start']
    with host.host.scene(folder,i,j,start) as (m,_,initial,raw):
        x = a.f.eef(raw)
        owners = []
        t0 = now()
        with host.observe(m,raw) as (z,chain,sent):
            # The original writer sees actual heights only. Force the initial
            # bit, NOT the eventual return tick or the skill's recorded heights.
            commands = host.writer('hybrid',0.,z,owners,*tapes,t0)
            motion,applied,_ = host.host.sim.execute(m,initial,k,None,commands)
        elapsed = now()-t0
    owner = ''.join(owners)
    dat = b''.join(sent)
    need(dat==applied.tobytes() and sha(dat)==motion['commands']==cell['expected'] and
         card.inspect_actions(owner,tapes,dat)[0]==cell['offers'] and elapsed<a.LIMIT, 'wrong actual writes')
    host.store(folder/'step.bin',dat)
    return dict(key=k,x=x,z=z[:-1],chain=chain,owner=owner,wall_ns=elapsed,motion=motion)


def setup(base):
    plan, rows, lookup = lock()
    order = permit(plan)
    need(order==read(HERE/'release.json') and not (HERE/'forced.json.gz').exists(), 'not authorized')
    tapes = originals(base,plan,lookup)
    root = base/('MOR-377-'+order['plan'][:12])
    return root,plan,rows,lookup,order,tapes


def dispatch(base):
    root,plan,rows,lookup,order,tapes = setup(base)
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',order)
    host.host.initialize(root)
    out = []
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=host.host.initialize,
                             initargs=(root,)) as verifier:
        for cell in missing(plan):
            k = cell['key']
            need(not (root/'STOP').exists() and read(HERE/'release.json')==order and
                 read(HERE/'plan.json')==plan and all(file_sha(HERE/n)==v for n,v in plan['sources'].items())
                 and a.lock()==plan['trial_plan'], 'halt or drift')
            folder = root/k
            folder.mkdir()
            save(folder/'issued.spent',k)
            data = control(folder,cell,tapes[cell['request']])
            save(folder/'measured.json',data)
            gc.collect()
            save(folder/'replay.spent',k)
            pid, replay, ns = verifier.submit(host.collected_replay,folder,k,cell['index'],cell['role']).result(timeout=240)
            need(pid!=os.getpid(),'not independent')
            data.update(replay=replay,replay_ns=ns)
            verify_forced(cell,data,lookup)
            save(folder/'confirmed.json',data)
            out.append(data)
            print('verified',len(out),cell['index'],cell['role'],flush=True)
    need(lock()[0]==plan and read(HERE/'release.json')==order, 'final drift')
    result,_ = report(plan,rows,lookup,out)
    save(root/'complete.json',result)
    print('complete',pin(result),result['after'],flush=True)


def publish(base):
    root,plan,rows,lookup,order,tapes = setup(base)
    need(read(root/'reserved.json')==order and {f.name for f in root.iterdir() if f.is_dir() and
         not f.name.startswith('worker-')}==set(order['keys']), 'missing or extra work')
    out = []
    for c in missing(plan):
        k = c['key']
        path = root/k
        data = read(path/'confirmed.json')
        native = (path/'step.bin').read_bytes()
        need(read(path/'issued.spent')==read(path/'replay.spent')==k and
             enc(read(path/'measured.json'))==enc({n:v for n,v in data.items() if n not in ('replay','replay_ns')})
             and sha(native)==c['expected'] and card.inspect_actions(data['owner'],tapes[c['request']],native)[0]==c['offers']
             and sha((path/'task.bddl').read_bytes())==a.task.generate(c['index'],c['role'])[0]['bddl'], 'evidence drift')
        out.append(data)
    result,table = report(plan,rows,lookup,out)
    need(enc(result)==enc(read(root/'complete.json')), 'different closure')
    a.packed(HERE/'forced.json.gz',out)
    save(HERE/'summary.json',result)
    with (HERE/'requests.csv').open('xb') as stream:
        stream.write(table)
    print(pin(verify()))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--dispatch',type=Path)
    mode.add_argument('--publish',type=Path)
    opt = cli.parse_args()
    if opt.dispatch:
        dispatch(opt.dispatch.resolve())
    else:
        publish(opt.publish.resolve())
