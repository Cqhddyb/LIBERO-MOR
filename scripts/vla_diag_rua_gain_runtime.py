"""CPU runner for fixed-gain pairs. The two policy processes receive ordinary observations only."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
import multiprocessing as mp
import os

import vla_diag_pair_runtime as rt
import vla_diag_rua_gain as g
from vla_diag_rua_gain import canonical, digest, h, need, pairs, read, save, sha, source


class Channel:
    """Only non-None proposals consume time. One shared clock for both writers."""
    def __init__(self, chunk):
        self.chunk = chunk
        self.t = 0
        self.original = bytearray()

    def wrap(self, peer):
        def ask(obs, cut):
            import numpy as np
            block, ns = peer(obs,cut)
            if block is None:
                return None, ns
            need(type(block) is np.ndarray and block.dtype==np.float32 and block.shape==(self.chunk,7) and
                 np.isfinite(block).all() and np.abs(block).max()<=1, 'invalid command before attenuation')
            self.original.extend(block.astype('<f4',copy=False).tobytes())
            out = block.copy()
            begin, end = max(0,g.BEGIN-self.t), min(self.chunk,g.END-self.t)
            if begin < end:
                out[begin:end,:3] *= np.float32(.5)
            self.t += self.chunk
            return out, ns
        return ask


def measure(folder,s,job,plan,upper_path,skill_path):
    import mujoco as mj
    need(g.sources()==plan['sources'] and read(folder/'issued.spent')==job['key']==folder.name, 'unissued or drift')
    actor = plan['actor']
    channel = Channel(actor['chunk'])
    states, contacts, rows = [], sha256(), []
    with rt.scene(folder,s,job,False) as (m,obs,start), ExitStack() as stack:
        def step(cmd):
            raw,_,_,_ = m.env.env.step(cmd)
            states.append(m.state())
            need(abs((float(m.d.time)-m.time)*20-len(states))<1e-6, 'missed physical tick')
            rows.append(m.signals())
            for a in (m.d.xpos[m.ids],m.d.xquat[m.ids],m.d.contact.geom[:m.d.ncon],
                      m.d.contact.pos[:m.d.ncon],m.d.contact.dist[:m.d.ncon]):
                contacts.update(a.nbytes.to_bytes(8,'little'))
                contacts.update(a.tobytes())
            return raw

        def attach(path,role):
            return channel.wrap(stack.enter_context(rt.peer(path,actor[role],actor['chunk'])))
        cameras = rt.Cameras(m,stack.enter_context(mj.Renderer(m.m,height=256,width=256)),start)
        upper = attach(upper_path,'upper')
        skill = attach(skill_path,'skill') if skill_path else None
        tape,wall,trace = rt.control(s,obs,step,cameras,m.j['instruction'],actor,upper,skill)
        sim_us = round((float(m.d.time)-m.time)*1e6)
    need(channel.t==s['ticks'], 'missing or duplicate proposals')
    for name,raw in [('proposal',channel.original),('applied',tape)]:
        with (folder/(name+'.bin')).open('xb') as out:
            out.write(raw)
    witness = g.proof(job['key'],bytes(channel.original),tape,trace['blocks'],actor['chunk'])
    trace.update(states=digest(states),raw=contacts.hexdigest(),commands=sha(tape),screen=digest(cameras.screen))
    wait = sum(b['upper_ns']+b['skill_ns'] for b in trace['blocks'])
    row = pairs.record(job,screen=cameras.screen,signals=rows,sim_us=sim_us,wall_ns=wall,wait_ns=wait)
    return row,trace,witness


def dispatch(cat,base,plan,pin,store,upper,skill):
    g.check(cat,base,plan,pin)
    actor = plan['actor']
    store = store.resolve(strict=True)
    need(store.is_dir() and not store.is_relative_to(h.ROOT),'use the original private external store')
    jobs = plan['registration']['jobs']
    # Require the original key store, including every spent baseline key, not just an empty folder.
    for r in base[2]['ledger']['records']:
        key = r['binding']['key']
        need(read(store/key/'issued.spent')==key and read(store/key/'measured.json')['record']==r,
             'cannot verify original store')
    def ready():
        need(not (store/'STOP').exists() and plan['sources']==g.sources() and source(upper)==actor['upper'] and
             (source(skill) if skill else None)==actor['skill'], 'stop or changed adapters')
    ready()
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    need(all(not (store/j['key']).exists() for j in jobs),'already issued; never retry')
    batch = rt.reserve(store,'batch-'+pin)
    save(batch/'plan.json',plan)
    starts = {s['id']:s for s in pairs.select(cat,plan['ids'])}
    ledger = dict(registration=plan['registration'], records=[])
    ev = dict(plan=pin, ledger=ledger, traces=[], proposals=[])
    opts = dict(max_workers=1, mp_context=mp.get_context('spawn'), initializer=rt.sim.initialize,
                initargs=(batch,rt.sim.locked()))
    with ProcessPoolExecutor(**opts) as primary, ProcessPoolExecutor(**opts) as verifier:
        for j in jobs:
            ready()
            s = starts[j['pair']]
            folder = rt.reserve(store,j['key'])
            save(folder/'issued.spent',j['key'])
            args = (folder,s,j)
            one,(row,tr,w) = primary.submit(rt.once,plan['sources']['host'],measure,*args,plan,upper,skill).result()
            save(folder/'measured.json',dict(record=row,trace=tr,proposal=w))
            token = dict(commands=tr['commands'],motion=digest(h.motion(s,row,tr)))
            ready()
            save(folder/'replay.spent',token)
            two,confirmation = verifier.submit(rt.once,plan['sources']['host'],rt.replay,*args,token,actor['chunk']).result()
            need(one!=two,'same verifier')
            tr.update(confirmation)
            h.audit(s,actor,row,tr)
            g.audit_filter(j,tr,w,actor['chunk'])
            save(folder/'trace.json',tr)
            ledger['records'].append(row)
            ev['traces'].append(tr)
            ev['proposals'].append(w)
            print('verified',j['pair'],j['side'],len(row['signals']),flush=True)
    ready()
    seal = digest(ev)
    result = g.verify(cat,base,plan,pin,ev,seal)
    save(batch/'evidence.json',ev)
    save(batch/'result.json',result)
    print(canonical(dict(pin=pin,seal=seal,report=digest(result))),flush=True)
