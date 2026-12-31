"""Single-lane physical probe. No automatic retries and no task-registry access."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gc
import gzip
from hashlib import sha256
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read391 as audit
from read391 import HERE, ROOT, PHASES, base, path, encode, need, pin, read, save, sha, task
import run389 as sim


def initialize(root, seal, prior):
    need(audit.lock() == seal, 'worker plan changed')
    sim.initialize(root, prior)


def tape(source, job, doc):
    unit = source/str(job['index'])/doc['arms'][job['first']]['key']
    data = (unit/'applied.bin').read_bytes()
    need(sha(data) == job['original'] and len(data) == 28*task.TICKS and
         encode(read(unit/'confirmed.json')) == encode(doc['arms'][job['first']]), 'wrong parent tape')
    return data


def primary(folder, job, doc, reference):
    import mujoco as mj
    import numpy as np
    need(read(folder/'issued.spent') == job['key'] == folder.name and sha(reference) == job['original'],
         'uncommissioned primary')
    i, j = job['index'], job['first']
    start = doc['screens'][j]['start']
    states, rows, raw = [], [], sha256()
    with sim.scene(folder,i,j,start) as (m,instruction,initial,obs), mj.Renderer(m.m,height=256,width=256) as view:
        def apply(u):
            observed, _, _, _ = m.env.env.step(u.copy())
            need(abs((float(m.d.time)-m.time)*20-len(states)-1) < 1e-6, 'tick drift')
            states.append(m.state())
            rows.append(m.signals())
            for a in (m.d.xpos[m.ids], m.d.xquat[m.ids], m.d.contact.geom[:m.d.ncon],
                      m.d.contact.pos[:m.d.ncon], m.d.contact.dist[:m.d.ncon]):
                raw.update(a.nbytes.to_bytes(8, 'little'))
                raw.update(a.tobytes())
            return observed

        def capture(camera):
            view.update_scene(m.d,camera=camera)
            rgb = view.render().copy()
            need(rgb.std() > 1 and m.state() == (states[-1] if states else initial['end']), 'invalid camera')
            return rgb

        if job['arm'].endswith('play'):
            source = iter(np.frombuffer(reference,dtype='<f4').reshape(task.TICKS,7))
        else:
            source = sim.commands(m,base.ARMS[j])
        proposed, applied, host = path.execute(instruction,obs,source,apply,capture,job['fault'])
        sim_us = round((float(m.d.time)-m.time)*1e6)
    req, actual = proposed.tobytes(), applied.tobytes()
    wire = path.transport(req,actual,reference,job['fault'])
    blocks = [pin(states[a:b]) for a,b in zip(path.BOUNDARIES,path.BOUNDARIES[1:])]
    motion = dict(key=job['key'], start=pin(start), states=pin(states), raw=raw.hexdigest(), sim_us=sim_us,
                  signals=rows, commands=sha(actual), halves=[sha(x.tobytes()) for x in np.split(applied,2)])
    for name, data in [('proposed.bin',req),('applied.bin',actual)]:
        with (folder/name).open('xb') as out:
            out.write(data)
    save(folder/'states.json',states)
    return dict(key=job['key'], host=host, wire=wire, state_blocks=blocks, motion=motion)


def replay(folder, job, doc):
    import numpy as np
    key, j = job['key'], job['first']
    need(read(folder/'replay.spent') == read(folder/'issued.spent') == folder.name == key, 'unauthorized replay')
    expected = read(folder/'observed.json')['motion']
    data = (folder/'applied.bin').read_bytes()
    need(sha(data) == expected['commands'], 'wrong tape')
    with sim.scene(folder,job['index'],j,doc['screens'][j]['start'],True) as (m,_,start,_):
        motion, _, ns = sim.execute(m,start,key,base.ARMS[j],np.frombuffer(data,dtype='<f4').reshape(task.TICKS,7))
    need(encode(motion) == encode(expected), 'independent physical replay mismatch')
    return dict(replayed=pin(motion), replay_ns=ns)


def run(fn,*args):
    gc.collect()
    try:
        return os.getpid(), fn(*args)
    finally:
        gc.collect()


def check_private(folder, job, doc, reference):
    obs = read(folder/'observed.json')
    done = read(folder/'verified.json')
    u, v = [(folder/(s+'.bin')).read_bytes() for s in ('proposed','applied')]
    states = read(folder/'states.json')
    need(read(folder/'issued.spent') == read(folder/'replay.spent') == folder.name == job['key'] and
         sha((folder/'task.bddl').read_bytes()) == task.generate(job['index'],job['first'])[0]['bddl'] and
         encode(obs) == encode({k:x for k,x in done.items() if k not in ('replayed','replay_ns')}) and
         encode(path.transport(u,v,reference,job['fault'])) == encode(done['wire']) and
         done['motion']['halves'] == [sha(v[:7840]),sha(v[7840:])] and len(states) == task.TICKS and
         pin(states) == done['motion']['states'] and all(audit.valid(x) for x in states) and
         [pin(states[a:b]) for a,b in zip(path.BOUNDARIES,path.BOUNDARIES[1:])] == done['state_blocks'],
         'raw record drift')
    audit.recount(done,job,doc)
    return done


def guard(root, order):
    need(not (root/'STOP').exists() and audit.lock() == order['plan'] and
         encode(read(HERE/(order['phase']+'.release.json'))) == encode(order), 'stop or identity drift')


def dispatch(root, source, order, data):
    root.mkdir(exist_ok=False)
    save(root/'reserved.json',order)
    records = []
    config = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=initialize,
                  initargs=(root,order['plan'],base.lock()))
    with ProcessPoolExecutor(**config) as main, ProcessPoolExecutor(**config) as verifier:
        for job in order['rows']:
            guard(root,order)
            doc = data[job['index']]
            reference = tape(source,job,doc)
            folder = root/job['key']
            folder.mkdir()
            save(folder/'issued.spent',job['key'])
            pid, row = main.submit(run,primary,folder,job,doc,reference).result(timeout=330)
            save(folder/'observed.json',row)
            guard(root,order)
            save(folder/'replay.spent',job['key'])
            other, verification = verifier.submit(run,replay,folder,job,doc).result(timeout=330)
            need(pid != other, 'replay process not independent')
            row.update(verification)
            save(folder/'verified.json',row)
            records.append(check_private(folder,job,doc,reference))
            if len(records)%5 == 0:
                audit.summarize(records,order['rows'][:len(records)],data)
            print('verified',len(records),job['index'],job['first'],job['arm'],flush=True)
    guard(root,order)
    card = audit.summarize(records,order['rows'],data)
    save(root/'complete.json',card)
    print('closed',audit.short(card))


def publish(root, source, order, data):
    need(encode(read(root/'reserved.json')) == encode(order) and
         {f.name for f in root.iterdir() if f.is_dir() and not f.name.startswith('worker-')} ==
         {r['key'] for r in order['rows']}, 'issue ledger mismatch')
    records = []
    for job in order['rows']:
        doc = data[job['index']]
        records.append(check_private(root/job['key'],job,doc,tape(source,job,doc)))
    card = audit.summarize(records,order['rows'],data)
    need(encode(read(root/'complete.json')) == encode(card), 'different completion')
    doc = dict(permit=pin(order),records=records,card=card)
    with (HERE/(order['phase']+'.json.gz')).open('xb') as out:
        out.write(gzip.compress(encode(doc)+b'\n', mtime=0))
    print('published',pin(audit.verify(order['phase'])))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    cli.add_argument('phase',choices=PHASES)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--dispatch',type=Path)
    mode.add_argument('--publish',type=Path)
    opt = cli.parse_args()
    data = audit.parent()
    source = opt.source.resolve(strict=True)
    need(source.is_dir() and not source.is_relative_to(ROOT), 'private parent required')
    jobs = audit.plan()['groups'][opt.phase]
    for j in jobs:
        tape(source,j,data[j['index']])
    if opt.check:
        print('input identities verified',pin(jobs),len({j['original'] for j in jobs}))
    else:
        order = audit.permit(opt.phase)
        work = (opt.dispatch or opt.publish).resolve(strict=True)
        need(work.is_dir() and not work.is_relative_to(ROOT) and not work.is_relative_to(source) and
             not (HERE/(opt.phase+'.json.gz')).exists() and not (HERE/'confirm.json.gz').exists(), 'closed')
        root = work/('MOR-391-'+opt.phase+'-'+order['plan'][:12])
        guard(root,order)
        (dispatch if opt.dispatch else publish)(root,source,order,data)
