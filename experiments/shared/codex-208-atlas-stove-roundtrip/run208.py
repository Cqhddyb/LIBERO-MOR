"""Commission cycles via Hybrid; replay saved actions without the host or the geometry controller."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import nullcontext
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import monotonic_ns

import numpy as np

import card208 as audit
from card208 import ARMS, H, HERE, PLAN, WALL_NS, encode, g, judge, need, p, read, save, sha
from native_reset import engine
from vla_diag_rua_fixture import FixtureHybrid, action_hash, validate
sys.path.insert(0,str(HERE.parent/'codex-155-atlas-fixture-commissioning'))
import dev155 as dev
import motion155 as policy


def initialize(root):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and all(os.environ.get(k)=='1' for k in
         ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS')), 'use single-thread CPU workers')
    folder = root/f'process-{os.getpid()}'
    os.environ['NUMBA_CACHE_DIR'] = str(folder/'numba')
    dev.stack(folder)
    need(p.locked()[1]==PLAN,'unexpected plan')


class Monitor:
    """Trusted judge; no policy may receive an instance or its underlying callbacks."""
    def __init__(self, env, job):
        self.env = env
        e = env.env
        self.m, self.d = m,d = env.sim.model._model, env.sim.data._data
        self.stove = e.fixtures_dict['flat_stove_1']
        self.other = e.obj_body_id[job['other']+'_1']
        self.j = m.joint('flat_stove_1_button').id
        self.q = int(m.jnt_qposadr[self.j])
        need(m.jnt_limited[self.j] and list(m.jnt_range[self.j])==[-.005,2.1], 'dial limits')
        self.knob = int(m.jnt_bodyid[self.j])
        roots = {m.body(e.robots[0].robot_model.root_body).id:'robot', self.other:'other',
                 m.body(self.stove.root_body).id:'stove'}
        need(len(roots)==3 and min(roots)>0, 'unexpected owners')
        self.labels = ['']*m.nbody
        self.moving = [False]*m.nbody
        for k in range(1,m.nbody):
            self.labels[k] = roots.get(k,self.labels[m.body_parentid[k]])
            self.moving[k] = k==self.knob or self.moving[m.body_parentid[k]]
        need(self.labels[self.knob]=='stove' and np.allclose(d.xaxis[self.j],[0.,0.,1.]),'unexpected knob')
        controller = e.robots[0].controller
        need(np.allclose(controller.output_max,[.05]*3+[.5]*3) and
             np.allclose(controller.output_min,[-.05]*3+[-.5]*3), 'unexpected OSC scale')

    def links(self):
        for idx in range(self.d.ncon):
            hit = self.d.contact[idx]
            u,v = (self.m.geom_bodyid[k] for k in hit.geom)
            if self.labels[v]=='robot':
                u,v = v,u
            yield self.labels[u],self.labels[v],self.moving[v],float(hit.dist)

    def measure(self):
        state = np.asarray(self.env.get_sim_state(),dtype='<f8')
        need(np.isfinite(state).all() and not self.d.warning.number.any(),'physics warning')
        angle = float(self.d.qpos[self.q])
        code = judge.state(angle)
        # The two native reads also set a display flag. Do not change the next observation.
        sites = self.stove.object_properties['vis_site_names']
        before = sites.copy()
        try:
            for op,key in [('turnon','1'),('turnoff','0')]:
                need(bool(self.env.env._eval_predicate([op,'flat_stove_1']))==(code==key),'predicate drift')
        finally:
            sites.clear()
            sites.update(before)
        return sha(state.tobytes()),angle,code

    def mark(self):
        self.xyz = self.d.xpos[self.other].copy()
        self.rot = self.d.xquat[self.other].copy()
        self.up = self.d.xmat[self.other].reshape(3,3)[2].copy()
        self.mm = self.deg = 0.

    def displacement(self, full):
        xyz = self.d.xpos[self.other]
        if full:
            other = self.d.xquat[self.other]
            cosine = abs(self.rot@other)/(np.linalg.norm(self.rot)*np.linalg.norm(other))
        else:
            other = self.d.xmat[self.other].reshape(3,3)[2]
            cosine = (self.up@other)/(np.linalg.norm(self.up)*np.linalg.norm(other))
        angle = float(np.degrees(np.arccos(np.clip(cosine,-1,1))))*(2 if full else 1)
        mm = float(1000*np.linalg.norm(xyz-self.xyz))
        need(np.isfinite(mm) and np.isfinite(angle),'nonfinite collateral')
        self.mm,self.deg = max(self.mm,mm),max(self.deg,angle)

    def handover(self,initial_obs):
        states,angles,flags = [],[],[]
        cross = background = False
        obs = initial_obs
        for t in range(31):
            if t:
                obs = self.env.env.step(np.array(g.NEUTRAL))[0]
            x,q,flag = self.measure()
            states.append(x)
            angles.append(q)
            flags.append(flag)
            for a,b,_,dist in self.links():
                cross |= bool(a and b and a!=b)
                background |= a=='robot' and not b and dist<0
            if t==20:
                self.mark()
            if t>=20:
                self.displacement(True)
        reset = dict(trace=sha(encode(states)),end=states[-1],q=angles,states=''.join(flags),
                     cross=cross,background=background,mm=self.mm,deg=self.deg)
        self.mark()
        self.start = self.d.time
        self.states,self.actions,self.angles,self.truth,self.contacts = [],[],[],[],[]
        return obs,reset

    def advance(self,u):
        need(u.dtype==np.float32 and u.shape==(7,) and np.isfinite(u).all() and np.abs(u).max()<=1,'bad action')
        self.actions.append(u.copy())
        obs = self.env.env.step(u.copy())[0]
        x,q,flag = self.measure()
        need(abs(self.d.time-self.start-len(self.actions)/20)<1e-7,'wrong physical clock')
        self.states.append(x)
        self.angles.append(q)
        self.truth.append(flag)
        self.displacement(False)
        mask = 0
        for a,b,moving,_ in self.links():
            if a=='robot' and b!='robot':
                mask |= 1 if moving else 2 if b=='other' else 4
        self.contacts.append(str(mask))
        return obs

    def evidence(self,reset):
        tape = np.stack(self.actions)
        validate(tape)
        prefix = dict(states=sha(encode(self.states[:H])),commands=action_hash(tape[:H]))
        events = dict(truth=''.join(self.truth),contacts=''.join(self.contacts),max_mm=self.mm,max_deg=self.deg)
        motion = dict(start=reset['end'],prefix=prefix,states=sha(encode(self.states)),commands=action_hash(tape),
                      angles=sha(np.array(self.angles,dtype='<f8').tobytes()),end=self.states[-1],events=events,
                      q_end=self.angles[-1])
        return tape,motion


def targets(m,op):
    row = dict(marks=dict(knob=m.d.xanchor[m.j].tolist(),knob_basis=m.d.xmat[m.knob].reshape(3,3).tolist()))
    path = list(policy.targets(op,1,row,dev.tcp(m.env)[0]))
    need(len(path)==H, 'short skill')
    return path


def control(m,job,arm,obs):
    before = monotonic_ns()
    host = FixtureHybrid(job['instruction'],obs,m.advance)
    for idx,op in enumerate(job['actions']):
        skill = idx<ARMS.index(arm)
        path = targets(m,op) if skill else None
        grant = host.delegate(H,frame=idx*H) if skill else nullcontext()
        with grant as lease:
            for t in range(H):
                need(monotonic_ns()-before<WALL_NS,'wall deadline')
                u = policy.command(path[t],dev.tcp(m.env)) if skill else np.array(g.NEUTRAL,dtype=np.float32)
                frame = idx*H+t
                response = host.submit([u.tolist()],frame=frame,lease=lease)
                need(response==dict(start=frame,end=frame+1,remaining=2*H-frame-1,
                     writer='skill' if skill else 'direct') and m.actions[-1].tobytes()==u.tobytes(),'action loss')
        need(host.owner==('closed' if idx else 'direct') and host.remaining==(1-idx)*H,'incorrect hand-back')
    elapsed = monotonic_ns()-before
    need(0<elapsed<WALL_NS and host.events==audit.grants(arm),'grant or wall drift')
    return host.events,elapsed


def trial(folder,i,arm,replay,expected):
    job,text = p.compile_task(i)
    key = job['keys'][arm]
    directory = folder/key
    path = directory/'task.bddl'
    if replay:
        need(read(directory/'attempt.json')==key, 'foreign ticket')
        save(directory/'replay.lock',key)
    else:
        directory.mkdir()
        save(directory/'attempt.json',key)
        with path.open('xb') as f:
            f.write(text.encode())
    need(sha(path.read_bytes())==job['bddl'],'wrong task bytes')
    from libero.libero.envs.bddl_utils import robosuite_parse_problem
    spec = robosuite_parse_problem(str(path))
    final = ['turn'+job['actions'][1],'flat_stove_1']
    need(spec['goal_state']==[final] and spec['initial_state'][-1]==final and len(spec['initial_state'])==3 and
         spec['obj_of_interest']==['flat_stove_1'] and ' '.join(spec['language_instruction'])==job['instruction'] and
         spec['objects']=={job['other']:[job['other']+'_1']} and len(spec['regions'])==2,'parser mismatch')
    env = engine(path,job['seed'])
    try:
        g.seed(job['seed'])
        initial = env.env.reset()
        m = Monitor(env,job)
        obs,reset = m.handover(initial)
        if expected is not None:
            need(encode(reset)==encode(expected),'changed handover')
        if audit.screen(job,reset):
            need(not replay and arm=='passive' and expected is None,'late exclusion')
            save(directory/'rejected.json',reset)
            return os.getpid(),reset,None
        if replay:
            tape = np.load(directory/'actions.npy',allow_pickle=False)
            validate(tape)
            for u in tape:
                m.advance(u)
            motion = m.evidence(reset)[1]
            need(encode(motion)==encode(read(directory/'primary.json')['motion']),'replay disagreement')
            result = sha(encode(motion))
            save(directory/'replayed.json',result)
            return os.getpid(),reset,result
        grants,elapsed = control(m,job,arm,obs)
        tape,motion = m.evidence(reset)
        with (directory/'actions.npy').open('xb') as f:
            np.save(f,tape,allow_pickle=False)
        doc = dict(key=key,motion=motion,grants=grants,wall_ns=elapsed)
        save(directory/'primary.json',doc)
        return os.getpid(),reset,doc
    finally:
        env.close()


def run(root,pin):
    pilot = pin is None
    earlier = [] if pilot else read(HERE/'pilot.json',pin)
    if not pilot:
        audit.report(earlier,True)
    need(p.locked()[1]==PLAN and (not pilot or not (HERE/'pilot.json').exists()) and
         not (HERE/'rest.json.gz').exists(),'wrong plan or sealed batch')
    root.mkdir(parents=True)
    ids = list(range(3) if pilot else range(3,24))
    save(root/'assignment.json',dict(plan=PLAN,pilot=pin,slots=ids))
    rows = []
    config = dict(mp_context=mp.get_context('spawn'),max_workers=1,initializer=initialize,initargs=(root,))
    with ProcessPoolExecutor(**config) as active, ProcessPoolExecutor(**config) as verifier:
        for i in ids:
            row = dict(index=i,bddl=p.compile_task(i)[0]['bddl'],reset=None,arms={})
            for arm in ARMS:
                pid,reset,d = active.submit(trial,root,i,arm,False,row['reset']).result()
                row['reset'] = reset
                if d is None:
                    break
                cpu,_,pin2 = verifier.submit(trial,root,i,arm,True,reset).result()
                need(pid!=cpu and pin2==sha(encode(d['motion'])),'not independently verified')
                row['arms'][arm] = dict(d,replay=pin2)
                print('replayed',i,arm,pin2,flush=True)
            verdict = audit.check(i,row)
            save(root/f'{i}.json',row)
            rows.append(row)
            print('screened',i,verdict['rejected'],verdict['eligible'],flush=True)
    doc = audit.report(earlier+rows,pilot)
    save(root/('pilot.json' if pilot else 'rest.json'),rows)
    print(doc['rows'],doc['eligible'],flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--pilot',action='store_true')
    mode.add_argument('--pin',help='SHA-256 of canonical pilot JSON including its final LF')
    args = parser.parse_args()
    need((args.pin is None)==args.pilot,'missing pilot')
    run(args.root.resolve(),args.pin)
