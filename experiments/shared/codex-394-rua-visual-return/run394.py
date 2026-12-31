"""Local Hybrid host. Only the RGB packet leaves the trusted controller over its binary pipe."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import redirect_stdout
import gc
import gzip
from hashlib import sha256
import json
import multiprocessing as mp
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read394 as audit
from read394 import (HERE,ROOT,PHASES,base,path,encode,need,pin,read,save,sha,task,wire,peer,sdk)
import run391 as old
import run389 as sim


def tape(source,job,doc):
    return old.tape(source,dict(job,first=job['selected']),doc)


def decision(folder,job,text,frames,channel):
    packet = wire.packet(text,frames)
    need(text==audit.text(job) and list(map(sha,frames))==job['images'] and
         not (folder.parent/'STOP').exists(),'not the approved decision window')
    with (folder/'packet.bin').open('xb') as out:
        out.write(packet)
    save(folder/'turn.spent',sha(packet))
    need(channel.write(packet)==len(packet),'short decision packet')
    channel.flush()
    line = sys.stdin.buffer.readline(20000)
    obj = json.loads(line)
    need(line==encode(obj)+b'\n' and set(obj)=={'reply','wait_ns'},'malformed response')
    save(folder/'raw.json',obj)
    return peer.project(obj['reply'],text,frames,'feedback',obj['wait_ns'],audit.sources()[3])


def primary(folder,job,doc,reference,channel):
    import numpy as np
    import mujoco as mj
    need(read(folder/'issued.spent')==job['key']==folder.name and sha(reference)==job['original'],
         'uncommissioned trial')
    i,j = job['index'],job['first']
    start = doc['screens'][j]['start']
    states,rows,raw,turns = [],[],sha256(),[]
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

        def decide(text,frames):
            need(len(states)==job['at'] and not turns,'wrong decision boundary')
            turn = decision(folder,job,text,frames,channel)
            turns.append(turn)
            return turn['value']

        servo = sim.commands(m,base.ARMS[job['selected']])
        proposed,applied,host,feedback = sdk.execute(instruction,obs,reference,servo,apply,capture,
            job['slot'],job['fault'],job['tool'],job['flip'],decide)
        need(len(turns)==1 and turns[0]['value'] is feedback,'missing decision')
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
    return dict(key=job['key'],host=host,wire=wire,state_blocks=blocks,motion=motion,turn=turns[0])


def check_private(folder,job,doc,reference):
    obs = read(folder/'observed.json')
    done = read(folder/'verified.json')
    files = {'issued.spent','replay.spent','turn.spent','packet.bin','raw.json','applied.bin','proposed.bin',
             'task.bddl','states.json','observed.json','verified.json'}
    need({f.name for f in folder.iterdir()}==files,'private trial content mismatch')
    with (folder/'packet.bin').open('rb') as f:
        packet,text,frames = wire.receive(f)
        need(not f.read(1) and text==audit.text(job) and read(folder/'turn.spent')==sha(packet),'wrong packet')
    response = read(folder/'raw.json')
    turn = peer.project(response['reply'],text,frames,'feedback',response['wait_ns'],audit.sources()[3])
    need(encode(turn)==encode(obs['turn']),'different raw decision')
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
    audit.recount(done,job)
    return done


def guard(root,order):
    need(not (root/'STOP').exists() and pin(read(HERE/'plan.json'))==order['plan'] and
         encode(read(HERE/(order['phase']+'.release.json')))==encode(order),'halt or plan mismatch')


def initialize(root,plan):
    need(base.lock()==plan,'native code drift')
    sim.initialize(root,plan)


def dispatch(root,source,order,data,channel):
    root.mkdir()
    save(root/'reserved.json',order)
    initialize(root,base.lock())
    records = []
    with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),initializer=initialize,
                             initargs=(root,base.lock())) as verifier:
        for job in order['jobs']:
            guard(root,order)
            doc = data[job['index']]
            reference = tape(source,job,doc)
            folder = root/job['key']
            folder.mkdir()
            save(folder/'issued.spent',job['key'])
            pid,row = old.run(primary,folder,job,doc,reference,channel)
            save(folder/'observed.json',row)
            guard(root,order)
            save(folder/'replay.spent',job['key'])
            other,receipt = verifier.submit(old.run,old.replay,folder,job,doc).result(timeout=330)
            need(pid!=other,'replay not independent')
            row.update(receipt)
            save(folder/'verified.json',row)
            records.append(check_private(folder,job,doc,reference))
            print('verified',len(records),flush=True)
    guard(root,order)
    need(audit.lock()==order['plan'],'changed sources')
    summary = audit.summarize(records,order['jobs'])
    save(root/'complete.json',summary)
    print('closed',pin(summary),flush=True)


def publish(root,source,order,data,seal):
    need(encode(read(root/'reserved.json'))==encode(order) and
         {p.name for p in root.iterdir() if not p.name.startswith('worker-')}==
         {'reserved.json','complete.json',*(j['key'] for j in order['jobs'])},'wrong closure')
    records = []
    for job in order['jobs']:
        doc = data[job['index']]
        records.append(check_private(root/job['key'],job,doc,tape(source,job,doc)))
    summary = audit.summarize(records,order['jobs'])
    need(pin(summary)==seal and encode(summary)==encode(read(root/'complete.json')),'seal mismatch')
    out = dict(release=pin(order),records=records,summary=summary)
    with (HERE/(order['phase']+'.json.gz')).open('xb') as f:
        f.write(gzip.compress(encode(out)+b'\n',mtime=0))
    print('published',pin(audit.verify(order['phase'])))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('source',type=Path)
    cli.add_argument('phase',choices=PHASES)
    cli.add_argument('--seal')
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',action='store_true')
    mode.add_argument('--drive',type=Path)
    mode.add_argument('--publish',type=Path)
    a = cli.parse_args()
    data = audit.sources()[1]
    source = a.source.resolve(strict=True)
    need(source.is_dir() and not source.is_relative_to(ROOT),'need private reference')
    jobs = audit.schedule(PHASES[a.phase])
    for job in jobs:
        tape(source,job,data[job['index']])
    if a.check:
        print('verified original tapes',pin(jobs),len(jobs))
    else:
        order = audit.approved(a.phase)
        base_dir = (a.drive or a.publish).resolve(strict=True)
        need(base_dir.is_dir() and not base_dir.is_relative_to(ROOT) and not base_dir.is_relative_to(source) and
             not (HERE/(a.phase+'.json.gz')).exists() and not (HERE/'confirm.json.gz').exists(),'closed or unsafe')
        root = base_dir/('MOR-394-'+a.phase+'-'+order['plan'][:12])
        guard(root,order)
        if a.drive:
            channel = sys.stdout.buffer
            with redirect_stdout(sys.stderr):
                dispatch(root,source,order,data,channel)
        else:
            publish(root,source,order,data,a.seal)
