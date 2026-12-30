"""Serial Atlas host. Build eight prefixes without external tapes. Never load 319 outcome records."""
import asyncio
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing as mp
import os
import sys
import traceback
import numpy as np

import vla_diag_rua_tabletop_participant as entry
from vla_diag_rua_tabletop_participant import bridge, need, pin, wire, v1, h, verify_camera
import host301 as old
from host301 import host, ph, api
from capture305 import FreshPair
import run319 as gate
from run319 import camera, control


def preflight():
    gate.preflight()
    need(old.r is gate.crossed and old.r.WAIT.tobytes()==h.IDLE and api is v1.api and
         not {'torch','mujoco','libero','robosuite'} & sys.modules.keys(),'invalid host')
    for q,t,j in entry.inputs():
        need(j==control.job(t['source']['index']) and q['slot']==j['slot'] and q['initial']==j['goal'] and
             q['reset']==j['reset'] and t['source']['prefix']==q['prefix'] and
             h.instruction(q['objects'],q['goal'])==control.cpu.scene(q['slot']).detail(q['goal'])['instruction'],
             'unregistered reset or user goal')
    print('PILOT',entry.PANEL,entry.protocol(),flush=True)


def safe(root):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         os.environ.get('LIBERO_CONFIG_PATH')==str(root/'config') and
         not (root/'STOP').exists() and not (root.parent/'STOP').exists(),'not a clean software process or stopped')


def rebuild(root,i):
    safe(root)
    q,_,j = entry.inputs()[i]
    folder = root/'rebuilt'/str(i//2)
    folder.mkdir()
    env,s = control.handover(j,folder,False)
    try:
        rec = control.previous.Recorder(env,s,j['goal'])
        path = control.w.commands(rec,s,j['goal'])[0]
        actions,states = [],[]
        def step(u):
            need(u.shape==(7,) and u.dtype==np.dtype('<f4') and len(actions)<280,'bad prefix')
            actions.append(u.copy())
            obs,_,_,_ = env.env.step(u.copy())
            control.w.pc.check_sim_healthy(env)
            states.append(camera.state(env))
            rec.tick(u[-1])
            return obs
        engine = control.w.pc.Exam('two transfers',env.env._get_observations(),step,budget=280,rgb=False)
        need(len(asyncio.run(control.w.pc.execute(engine,path)))==14,'incomplete first skill')
        tape = np.asarray(actions,dtype='<f4')
        need(tape.shape==(280,7) and h.sha(tape.tobytes())==q['prefix'] and states[-1]==q['handback'],
             'did not reproduce the registered prefix')
        old.save_tape(folder,tape)
        wire.save(folder/'trace.json',pin(states))
        return q['prefix']
    finally:
        env.close()


def source(root,i):
    q,t,j = entry.inputs()[i]
    first = root/'rebuilt'/str(i//2)
    tape = old.read_tape(first)
    trace = v1.read(first/'trace.json')
    need(first.resolve(strict=True)==first and h.sha((first/'episode.bddl').read_bytes())==j['bddl'] and
         tape.dtype==np.dtype('<f4') and tape.shape==(280,7) and h.sha(tape.tobytes())==q['prefix'] and
         h.valid(trace),'altered scene or first actions')
    return q,t,j,first,tape,trace


def live(folder,sim,pipe,before):
    import mujoco as mj
    def factory():
        model = sim.env.sim.model._model
        model.vis.quality.offsamples = 0
        return mj.Renderer(model,height=256,width=256)
    def render(renderer):
        raw = ph.r.frames.images(sim.env,renderer)
        rgb = ph.r.frames.colors(raw)
        if len(sim.actions)==280:
            need(sim.states[-1]==sim.q['handback'] and rgb==sim.q['rgb'],'wrong hand-back')
        return tuple(raw[k+'_color'].tobytes() for k in camera.sensor.CAMERAS)
    with FreshPair(sim,factory,render) as sensor:
        sim.capture = sensor.capture
        reset = h.clock()-before
        receipt = api.run(folder,sim.registration,sim,host.relay(pipe))
    elapsed = h.clock()-before
    tape,proof = sim.finish(receipt)
    row = dict(index=sim.q['index'],registration=sim.registration,receipt=receipt,reset_ns=reset,
               elapsed_ns=elapsed,physical=pin(proof),camera=sensor.evidence())
    verify_camera(row)
    old.save_tape(folder,tape)
    wire.save(folder/'proof.json',proof)
    wire.save(folder/'primary.json',row)
    return proof


def trial(root,plan,i,pipe):
    folder = root/'trials'/str(i)
    env = None
    try:
        safe(root)
        q,t,j,start,prefix,trace = source(root,i)
        ticket = dict(plan=pin(plan),question=pin(q))
        if pipe is not None:
            folder.mkdir()
            wire.save(folder/'start.json',ticket)
        else:
            need(v1.read(folder/'start.json')==ticket,'wrong replay')
            wire.save(folder/'replay.lock',ticket)
        before = h.clock()
        env,s = control.handover(j,start,True)
        if pipe is not None:
            sim = old.NewParticipant(env,s,prefix,q,plan)
            proof = live(folder,sim,pipe,before)
            need(proof['states'][0]==trace,'first segment drift')
            pipe.send_bytes(b'')
            return i
        row = v1.read(folder/'primary.json')
        proof = v1.read(folder/'proof.json')
        need(pin(proof)==row['physical'] and proof['states'][0]==trace,'changed proof')
        row['replay'] = ph.replay(env,s,t,prefix,old.read_tape(folder),row['registration'],row['receipt'],proof)
        v1.validate(q,plan,row)
        verify_camera(row)
        wire.save(folder/'verified.json',row)
        return row
    except BaseException:
        if folder.is_dir() and not (folder/'error.txt').exists():
            with (folder/'error.txt').open('x',encoding='utf8') as out:
                out.write(traceback.format_exc())
        if pipe is not None:
            pipe.send_bytes(b'failed')
        raise
    finally:
        if pipe is not None:
            pipe.close()
        if env is not None:
            env.close()
        gc.collect()


def collect(root,plan):
    """Re-read private bytes, including partial tapes. Return only the sealed ledger and digest."""
    need(v1.read(root/'spent.json')==pin(plan)==pin(v1.read(root/'plan.json')),'unknown plan')
    rows = []
    for i in plan['ids']:
        q,_,_,_,prefix,trace = source(root,i)
        folder = root/'trials'/str(i)
        row = v1.read(folder/'verified.json')
        proof,tape = v1.read(folder/'proof.json'),old.read_tape(folder)
        doc = row['receipt']
        private = folder/doc['session']
        n = len(doc['returns'])
        need(folder.resolve(strict=True)==folder and private.resolve(strict=True)==private and
             not (folder/'error.txt').exists() and v1.read(folder/'start.json')==v1.read(folder/'replay.lock')==
             dict(plan=pin(plan),question=pin(q)) and pin(row)==pin(dict(v1.read(folder/'primary.json'),
             replay=row['replay'])) and pin(doc)==pin(v1.read(private/'sealed.json')) and
             v1.read(private/'started.json')==dict(schema=api.VERSION,registration=pin(row['registration'])) and
             pin(proof)==row['physical'] and proof['states'][0]==trace and tape.shape==(280*n,7) and
             tape.dtype==np.dtype('<f4') and tape[:280].tobytes()==prefix.tobytes() and
             proof['commands']==[h.sha(tape[:k].tobytes()) for k in h.base.ENDS[:n]] and
             proof['ends']==[v['end']['state'] for v in doc['returns']],'changed physical evidence')
        for k,g in enumerate(doc['returns']):
            grant = v1.read(private/f'grant{k}.json')
            need(grant.pop('token')==pin(grant)==g['grant'] and pin(v1.read(private/f'return{k}.json'))==pin(g),
                 'grant/return mismatch')
        row['events'] = []
        for d in doc['decisions']:
            issue = v1.read(private/(d['field']+'.issued'))
            need(pin(v1.read(private/(d['field']+'.returned')))==pin(d) and
                 pin(issue)==pin({k:v for k,v in d.items() if k not in ('reply','value','wait_ns','ready_ns')}),
                 'changed question')
            row['events'].append(v1.read(folder/(d['field']+'.event')))
        rows.append(row)
    entry.validate(plan,rows)
    return dict(plan=plan,records=rows,digest=pin(rows))


def run(root,plan,peer):
    preflight()
    identity = plan['config']['participant']
    need(root.resolve(strict=True)==root and entry.freeze(identity,peer)==plan,'changed executable')
    wire.save(root/'spent.json',pin(plan))
    need(control.cpu.g.configure(root)==control.cpu.g.prior()['stack'],'different physics stack')
    (root/'rebuilt').mkdir()
    (root/'trials').mkdir()
    ctx = mp.get_context('spawn')
    def pool():
        return ProcessPoolExecutor(max_workers=1,mp_context=ctx,initializer=camera.initialize)
    ids = plan['ids']
    with pool() as builder:
        for i in ids[::2]:
            digest = builder.submit(rebuild,root,i).result()
            need(digest==entry.inputs()[i+1][0]['prefix'],'unmatched first tape')
    print('PREFIXES',len(ids)//2,flush=True)
    need(entry.freeze(identity,peer)==plan,'changed worker before launch')
    seen = set()
    with wire.worker([str(peer)],plan['config']['seconds_per_inner_exchange']) as ask, pool() as active:
        def deliver(i,line):
            need(not (root/'STOP').exists() and not (root.parent/'STOP').exists(),'stopped')
            result,event = bridge.bridge(line,ask,'composed','direct')
            wire.save(root/'trials'/str(i)/(event['field']+'.event'),event)
            return result
        for i in ids:
            left,right = ctx.Pipe()
            with left,right:
                future = active.submit(trial,root,plan,i,right)
                host.bridge({i:left},deliver,seen)
                need(future.result()==i,'wrong simulation')
            print('DELIVERED',i,flush=True)
    need(entry.freeze(identity,peer)==plan,'executable changed during run')
    with pool() as judge:
        for i in ids:
            judge.submit(trial,root,plan,i,None).result()
            print('REPLAY',i,flush=True)
    doc = collect(root,plan)
    need(len(seen)==sum(len(r['events']) for r in doc['records']),'missing calls')
    wire.save(root/'ledger.json',doc)
    wire.save(root/'seal.json',pin(doc))
    print('SEALED',len(ids),pin(doc),flush=True)
