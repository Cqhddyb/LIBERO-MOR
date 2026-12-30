"""Privileged physics host. Old four-arm results and model code never enter the controller."""
import asyncio
from functools import lru_cache
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-293-rua-split-repair')]
import plan300 as p
from plan300 import api,h,need,pin,wire
import run293 as r

ROSTER = '6aa027a73ea36d866242928a075866aceb8075acd79cd20071e074cae3c6ef5a'


@lru_cache(None)
def roster():
    views = [row['views'][1] for k in ('pilot','rest') for row in r.original.load(r.frames.HERE,k)]
    rows = p.build(r.roster(),views)
    need(pin(rows)==ROSTER and r.WAIT.tobytes()==h.IDLE and r.frames.sensor.CAMERAS==
         ('agentview','robot0_eye_in_hand'),'changed runtime order')
    return rows


def job(source,i):
    q = roster()[i]
    t,j,src,_,prefix = r.evidence(source,4*(i//2))
    need(t['branch']==q['initial'] and q['reset']==j['reset'] and h.sha(prefix.tobytes())==q['prefix'],
         'unregistered prefix')
    return q,t,j,src,prefix


def capture(env):
    import mujoco as mj
    model = env.sim.model._model
    model.vis.quality.offsamples = 0
    with mj.Renderer(model,height=256,width=256) as renderer:
        raw = r.frames.images(env,renderer)
    r.frames.colors(raw)
    return tuple(raw[c+'_color'].tobytes() for c in r.frames.sensor.CAMERAS)


def resolve(operation):
    """Translate a single requested skill. Never infer B's destination from A."""
    who,dest = operation
    if operation==('wait',None):
        return None,0
    need(who in ('first','second') and dest in ('p','r'),'invalid skill')
    b = int(who=='second')
    goal, = [g for g in h.base.GOALS if g.split('-')[b][-1]==dest]
    return goal,b


def normalized(streams,names):
    other = streams['collateral']
    need(set(streams['fingers'])==set(names) and set(other['by_body'])=={names[-1]},'unknown role')
    return dict(atoms=streams['atoms'],fingers={role:streams['fingers'][k]
                for role,k in zip(h.ROLES,names,strict=True)},collateral=dict(other,
                by_body=dict(bystander=other['by_body'][names[-1]])))


def readout(rec,s,codes):
    names = list(map(r.bank.inst,s.objects))
    need(names[-1]==r.bank.inst(r.bank.BYSTANDER) and (s.a,s.b)==tuple(s.objects[:2]),'wrong objects')
    other = r.metrics._collateral({names[-1]},rec.poses,rec.robot_touch,rec.fingers,840,set(names))
    streams = dict(atoms={k:''.join(map(str,col)) for k,col in zip(h.base.ATOMS,zip(*codes),strict=True)},
                   fingers={k:''.join(str(m.get(k,0)) for m in rec.fingers) for k in names},collateral=other)
    return streams,[r.w.event(rec,k,j) for j,k in enumerate((names[0],names[0],names[1]))]


def displacements(rec,s):
    out = []
    for j,obj in enumerate((s.a,s.a,s.b)):
        points = np.asarray(rec.poses[r.bank.inst(obj)][280*j:280*(j+1)+1])[:,:3]
        out.append([[float(d[2]),float(np.linalg.norm(d[:2]))] for d in points[1:]-points[0]])
    return out


class Sim:
    def __init__(self,env,s,prefix,q,profile):
        self.env,self.s,self.q,self.prefix = env,s,q,prefix
        self.registration = p.registration(q,profile,r.frames.state(env))
        self.session,self.chain = self.registration['session'],self.registration['chain']
        need(h.instruction(q['objects'],q['goal'])==s.detail(q['goal'])['instruction'],'goal vocabulary')
        self.rec = r.previous.Recorder(env,s,q['initial'])
        self.rec.horizon = 840
        self.obs = env.env._get_observations()
        self.owner = 'supervisor'
        self.actions,self.states,self.codes,self.modes = [],[],[],[]
        self.applied = []
        self.native = env.env.step
        self.env.env.step = self.delivered

    def stamp(self):
        elapsed = self.rec.d.time-self.rec.clock.sim_s[0]
        return dict(session=self.session,state=r.frames.state(self.env),chain=self.chain,owner=self.owner,
                    tick=len(self.actions),sim_us=round(float(elapsed)*1e6))

    def capture(self):
        n = len(self.actions)
        need(n in (280,560) and self.owner=='supervisor','capture outside a decision')
        pair = capture(self.env)
        if n==280:
            need(self.states[-1]==self.q['handback'] and list(map(h.sha,pair))==self.q['rgb'],
                 'different measured hand-back')
        return pair

    def delivered(self,u):
        # Receipt is at the simulator action boundary, not a claim about achieved joint angles.
        self.applied.append(u.tobytes())
        return self.native(u)

    def execute(self,token,operation,confirm):
        start = len(self.states)
        need(start in (0,280,560) and self.owner=='supervisor','invalid takeover')
        self.owner = token
        def step(u):
            need(u.dtype==np.dtype('<f4') and u.shape==(7,) and self.owner==token,'bad control')
            requested = u.tobytes()
            self.actions.append(u.copy())
            self.obs,_,_,_ = self.env.env.step(u.copy())
            need(len(self.applied)==len(self.actions),'action count mismatch')
            r.w.pc.check_sim_healthy(self.env)
            self.states.append(r.frames.state(self.env))
            self.rec.tick(u[-1])
            row = r.w.pc.atom_codes(self.env,self.rec,self.s)
            native = all(row[h.base.ATOMS.index(k)]&1 for k in self.q['initial'].split('-'))
            need(self.rec.satisfied[-1]==native==bool(self.env.env._check_success()),'native disagreement')
            self.codes.append(row)
            self.chain = h.advance(self.chain,self.applied[-1])
            if len(self.actions)==start+280:
                self.owner = 'supervisor'
            confirm(requested,self.applied[-1])
            return self.obs
        if start==0:
            need(operation==('first',self.q['initial'][1]),'wrong prefix delegation')
            self.modes.append('prefix')
            for u in self.prefix:
                step(u)
        else:
            goal,b = resolve(operation)
            need(b==int(start==560) and (start==280 or goal is not None),'wrong skill order')
            path = r.plan(self.rec,self.s,goal,b)
            if path is None:
                self.modes.append('idle' if goal is None else 'unsupported')
                for _ in range(280):
                    step(r.WAIT)
            else:
                self.modes.append('move')
                engine = r.w.pc.Exam('return and route',self.obs,step,budget=280,rgb=False)
                need(len(asyncio.run(r.w.pc.execute(engine,path)))==14,'partial skill')

    def evidence(self):
        self.streams,self.events = readout(self.rec,self.s,self.codes)
        return dict(end=self.stamp(),events=self.events,modes=self.modes,motion=displacements(self.rec,self.s),
                    streams=normalized(self.streams,list(map(r.bank.inst,self.s.objects))))

    def finish(self,row):
        tape = np.asarray(self.actions,dtype='<f4')
        n = len(tape)
        full = r.metrics.clock_report(self.rec.clock.fields(),n,None)['full']
        need(abs(full['sim_s']*1e6-row['simulated_us'])<1 and tape.tobytes()==b''.join(self.applied),
             'non-physical execution or lost command')
        proof = trace(tape,self.states)
        if n==840:
            proof = dict(proof,events=self.events,streams=self.streams,modes=self.modes,sim_us=42_000_000)
        self.env.env.step = self.native
        return tape,proof


def trace(tape,states):
    n = len(tape)
    need(len(states)==n and n in h.base.ENDS and tape.shape==(n,7) and tape.dtype==np.dtype('<f4'),'bad tape')
    ends = range(280,n+1,280)
    return dict(commands=[h.sha(tape[:k].tobytes()) for k in ends],states=[pin(states[:k]) for k in ends],
                ends=[states[k-1] for k in ends])


def replay(env,s,t,prefix,tape,reg,row,physical):
    """Fresh process. Drive only the saved tape, never replan or consult a worker."""
    need(api.verify(reg,row) and reg['state']==r.frames.state(env) and
         reg['initial']==t['branch'] and len(tape)==280*len(row['returns']) and
         tape[:280].tobytes()==prefix.tobytes(),'changed before replay')
    native = env.env.step
    states,stamps,views = [],[],[]
    chain = reg['chain']
    before = env.sim.data._data.time
    user = api.validate(reg)
    def step(u):
        nonlocal chain
        k = len(states)
        need(u.tobytes()==tape[k].tobytes(),'unexpected replay action')
        result = native(u)
        r.w.pc.check_sim_healthy(env)
        states.append(r.frames.state(env))
        chain = h.advance(chain,u.tobytes())
        rec = row['returns'][k//280]
        tick = k+1
        us = round(float(env.sim.data._data.time-before)*1e6)
        need(us==tick*50000,'changed sim clock')
        end = tick%280==0
        stamps.append(dict(session=reg['session'],tick=tick,state=states[-1],chain=chain,
                           sim_us=us,owner='supervisor' if end else rec['grant']))
        if end:
            need(pin(stamps[-280:])==rec['history'] and stamps[-1]==rec['end'],'replay delivery drift')
            if tick<=560:
                d = row['decisions'][k//280]
                pair = capture(env)
                packet = wire.payload(api.prompt(user,d['field']),b''.join(pair))
                need([h.sha(b) for b in pair]==d['rgb'] and h.sha(packet[:-1])==d['packet'] and
                     r.frames.state(env)==states[-1],'different replay observation')
                views.append(d['packet'])
        return result
    env.env.step = step
    try:
        if len(tape)==840:
            ticket = dict(t,arm=row['arm'])
            obj,used,_ = r.episode(env,s,ticket,prefix,tape)
            need(used.tobytes()==tape.tobytes(),'action drift')
            outcome = h.judge.adjudicate(reg['goal'],list(map(r.bank.inst,s.objects)),row['arm'],
                                          obj['streams'],obj['events'],obj['modes'])
            need(pin(outcome)==pin(row['outcome']),'different target adjudication')
        else:
            for u in tape:
                step(u.copy())
            obj = trace(tape,states)
    finally:
        env.env.step = native
    need(pin(obj)==pin(physical) and [d['packet'] for d in row['decisions']]==views,'replay mismatch')
    return dict(physical=pin(obj),images=views,ticks=len(tape))
