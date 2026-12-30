"""Generate the controlled prefix from a fresh Atlas reset. Never read a historical action tape."""
import asyncio
from concurrent.futures import ProcessPoolExecutor
import json
import gc
import multiprocessing as mp
import os
from pathlib import Path
import sys
import numpy as np

import vla_diag_rua_online as entry
from vla_diag_rua_online import api,h,need,pin,wire
import physical300 as ph
from physical300 import r
import run300 as host


def inputs(i):
    need(type(i) is int and 0<=i<600,'bad position')
    q = ph.roster()[i]
    t = r.roster()[4*(i//2)]
    j = r.original.job(t['source']['index'])
    need(q['index']==i and q['initial']==j['goal']==t['branch'] and q['reset']==j['reset'] and
         q['prefix']==t['source']['prefix'] and q['slot']==j['slot'],'unregistered reset')
    return q,t,j


def save_tape(folder,tape):
    with (folder/'actions.npy').open('xb') as f:
        np.save(f,tape,allow_pickle=False)


def read_tape(folder):
    file = folder/'actions.npy'
    need(file.resolve(strict=True)==file,'indirect motion source')
    return np.load(file,allow_pickle=False)


def rebuild(folder,i):
    # Only the first 14 waypoints are applied, no queries and no attempts at the second object.
    q,_,j = inputs(i)
    folder.mkdir()
    env,scene = r.original.handover(j,folder,False)
    try:
        s = r.original.vocabulary(scene,j['goal'])
        rec = r.previous.Recorder(env,s,j['goal'])
        path = r.w.commands(rec,s,j['goal'])[0]
        actions = []
        def step(u):
            need(u.shape==(7,) and u.dtype==np.dtype('<f4') and len(actions)<280,'bad prefix')
            actions.append(u.copy())
            obs,_,_,_ = env.env.step(u.copy())
            r.w.pc.check_sim_healthy(env)
            rec.tick(u[-1])
            return obs
        bridge = r.w.pc.Exam('two transfers',env.env._get_observations(),step,budget=280,rgb=False)
        need(len(asyncio.run(r.w.pc.execute(bridge,path)))==14,'missing prefix substeps')
        tape = np.asarray(actions,dtype='<f4')
        need(tape.shape==(280,7) and h.sha(tape.tobytes())==q['prefix'] and
             r.frames.state(env)==q['handback'],'prefix did not reproduce; do not score')
        save_tape(folder,tape)
        wire.save(folder/'rebuilt.json',dict(prefix=q['prefix'],reset=q['reset'],handback=q['handback']))
        return q['prefix']
    finally:
        env.close()


class NewParticipant(ph.Sim):
    def __init__(self,env,s,prefix,q,plan):
        self.env,self.s,self.q,self.prefix = env,s,q,prefix
        self.registration = entry.registration(plan,q,r.frames.state(env))
        self.session,self.chain = self.registration['session'],self.registration['chain']
        need(api.validate(self.registration)==s.detail(q['goal'])['instruction'],'wrong instruction')
        self.rec = r.previous.Recorder(env,s,q['initial'])
        self.rec.horizon = 840
        self.obs = env.env._get_observations()
        self.owner = 'supervisor'
        self.actions,self.states,self.codes,self.modes,self.applied = [],[],[],[],[]
        self.native = env.env.step
        env.env.step = self.delivered


def trial(root,plan,i,pipe):
    folder = root/'trials'/str(i)
    env = None
    try:
        q,t,j = inputs(i)
        start = root/'rebuilt'/str(i//2)
        prefix = read_tape(start)
        need(prefix.shape==(280,7) and prefix.dtype==np.dtype('<f4') and
             h.sha(prefix.tobytes())==q['prefix'] and os.environ.get('CUDA_VISIBLE_DEVICES')=='' and
             'torch' not in sys.modules and os.environ['LIBERO_CONFIG_PATH']==str(root/'config'),'unsafe trial')
        if pipe is not None:
            folder.mkdir()
        wire.save(folder/('issued.json' if pipe is not None else 'replay.lock'),dict(plan=pin(plan),ticket=pin(q)))
        t0 = h.clock()
        env,scene = r.original.handover(j,start,True)
        s = r.original.vocabulary(scene,j['goal'])
        if pipe is not None:
            sim = NewParticipant(env,s,prefix,q,plan)
            reset = h.clock()-t0
            doc = api.run(folder,sim.registration,sim,host.relay(pipe))
            wall = h.clock()-t0
            tape,physical = sim.finish(doc)
            save_tape(folder,tape)
            wire.save(folder/'proof.json',physical)
            wire.save(folder/'primary.json',dict(registration=sim.registration,receipt=doc,index=i,reset_ns=reset,
                                                elapsed_ns=wall,physical=pin(physical)))
            pipe.send_bytes(b'')
            return i
        row = entry.read(folder/'primary.json')
        proof = entry.read(folder/'proof.json')
        need(row['physical']==pin(proof) and row['index']==i,'bad trial record')
        outcome = ph.replay(env,s,t,prefix,read_tape(folder),row['registration'],row['receipt'],proof)
        row['replay'] = outcome
        entry.validate(q,plan,row)
        wire.save(folder/'verified.json',row)
        return row
    except BaseException:
        if pipe is not None:
            pipe.send_bytes(b'failed')
        raise
    finally:
        if pipe is not None:
            pipe.close()
        if env is not None:
            env.close()
        del env
        gc.collect()


def run(root,plan,worker):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.getenv('GALLIUM_DRIVER')=='llvmpipe' and
         os.getenv('MUJOCO_GL')=='egl' and not os.environ.get('MUJOCO_EGL_DEVICE_ID') and
         not {'mujoco','torch','libero'} & set(sys.modules),'start a fresh software-only process')
    need(root.resolve(strict=True)==root and entry.ROSTER==ph.ROSTER==pin(ph.roster()),'changed plan')
    wire.save(root/'spent.json',pin(plan))
    need(r.cpu.g.configure(root)==r.cpu.g.prior()['stack'],'wrong physics stack')
    (root/'rebuilt').mkdir()
    (root/'trials').mkdir()
    ctx = mp.get_context('spawn')
    def pool():
        return ProcessPoolExecutor(max_workers=1,mp_context=ctx,initializer=r.frames.swap.old.initialize)
    ids = plan['ids']
    with pool() as builder:
        for i in ids[::2]:
            value = builder.submit(rebuild,root/'rebuilt'/str(i//2),i).result()
            need(value==ph.roster()[i]['prefix']==ph.roster()[i+1]['prefix'],'different pair')
    print('Rebuilt',len(ids)//2,'controlled prefixes',flush=True)
    if worker is not None:
        need(entry.freeze(plan['panel'],plan['identity'],worker)==plan,'worker changed before startup')
    argv = [str(worker)] if worker is not None else [sys.executable,'-B','-I','-S',str(entry.HERE/'selftest301.py')]
    seen = set()
    with wire.worker(argv,plan['timeout_s']) as ask,pool() as active:
        for i in ids:
            left,right = ctx.Pipe()
            def deliver(index,packet):
                line = ask(packet)
                doc = wire.parse_reply(line,entry.read_next_question(packet))
                need(doc in (*api.VALUES,'INVALID') and line==wire.encode(json.loads(line))+b'\n',
                     'require one canonical boolean reply or explicit INVALID')
                return line
            with left,right:
                result = active.submit(trial,root,plan,i,right)
                host.bridge({i:left},deliver,seen)
                need(result.result()==i,'wrong simulation')
            print('Delivered',i,flush=True)
    with pool() as judge:
        rows = [judge.submit(trial,root,plan,i,None).result() for i in ids]
    need(sum(len(row['receipt']['decisions']) for row in rows)==len(seen),'missing responses')
    wire.save(root/'ledger.json',dict(plan=plan,records=rows,digest=pin(rows)))
    print('Replayed',len(rows),'positions:',pin(rows),flush=True)
