"""Commission the quantitative drawer pair with privileged waypoints. No policy or physical-clock claims."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import ctypes
import gzip
from hashlib import sha256
import multiprocessing as mp
import os
from pathlib import Path
import shutil
import sys
from time import perf_counter_ns as clock

sys.path.insert(0,str(Path(__file__).resolve().parent))
import aperture434 as plan
from aperture434 import HERE,ROOT,task,need,canonical,digest,read,save,source
from vla_diag_pair_host import sha


def resources(store):
    mem = (ctypes.c_uint64*8)()
    mem[0] = ctypes.sizeof(mem)
    need(sys.platform=='win32' and ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)) and
         mem[2]>8*2**30 and shutil.disk_usage(store).free>20*2**30 and not (store/'STOP').exists(),
         'stopped or insufficient capacity')


def put(path, data):
    with path.open('xb') as f:
        f.write(data)


class Drawer:
    def __init__(self,env,job):
        import numpy as np
        from run213 import NEUTRAL,seed
        self.env,self.job = env,job
        e = env.env
        plan.inspect(job,e.parsed_problem)
        need(not e.use_camera_obs and e.action_dim==7, 'unexpected observation or action')
        seed(job['seed'])
        e.reset()
        m,d = env.sim.model._model,env.sim.data._data
        self.m,self.d = m,d
        cab = job['cabinet']+'_1'
        joints = []
        for level in task.LEVELS:
            joint, = e.object_sites_dict[cab+'_'+level+'_region'].joints
            joints.append(m.joint(joint).id)
        self.address = m.jnt_qposadr[joints]
        self.butter = e.obj_body_id['butter_1']
        top,middle,bottom = [int(m.jnt_bodyid[j]) for j in joints]
        fixture = m.body(e.fixtures_dict[cab].root_body).id
        robot, = e.robots
        need(np.allclose(robot.controller.output_max,[.05]*3+[.5]*3) and
             np.allclose(robot.controller.output_min,[-.05]*3+[-.5]*3),'OSC drift')
        labels = {top:0,self.butter:1,middle:2,bottom:3,fixture:4,m.body(robot.robot_model.root_body).id:5}
        need(len(labels)==6 and min(labels)>0,'bad owners')
        body = [-1]*m.nbody
        for i in range(1,m.nbody):
            body[i] = labels.get(i,body[m.body_parentid[i]])
        self.geom = [body[i] for i in m.geom_bodyid]
        self.handle, = [k for k in range(m.ngeom) if self.geom[k]==0 and m.geom_group[k]==0 and
                        -.12<m.geom_pos[k,1]<-.095 and .035<max(m.geom_size[k])<.055]
        history,qpos,xyz,supports = [],[],[],[]
        for t in range(1,31):
            e.step(np.asarray(NEUTRAL))
            history.append(self.state())
            if t>=20:
                touched,support = self.contacts()
                need(not touched and support,'bad initial contact or support')
                qpos.append(d.qpos[self.address].copy())
                xyz.append(d.xpos[self.butter].copy())
                supports.append(support)
        self.support = set.intersection(*supports)
        self.x0,self.rot = xyz[-1],d.xquat[self.butter].copy()
        shift = np.linalg.norm(np.array(xyz)-xyz[0],axis=1).max()
        excursion = np.ptp(np.array(qpos),axis=0).max()
        q = self.joints()
        need(self.support and excursion<=.001 and shift<=.002 and -160000<=q[0]<-140000 and
             all(0<x<=10000 for x in q[1:]) and e._check_success() and
             np.allclose(d.xaxis[joints],[0,job['side'],0],rtol=0,atol=1e-7),'unstable or invalid handover')
        self.time = float(d.time)
        self.start = dict(reset=digest(history),end=self.state(),q_um=q,drawer_drift_um=round(float(excursion)*1e6),
                          butter_drift_um=round(float(shift)*1e6),fixture=digest([d.xpos[fixture].tolist(),
                          d.xquat[fixture].tolist(),d.geom_xpos[self.handle].tolist()]))

    def state(self):
        import numpy as np
        state = np.asarray(self.env.get_sim_state(),dtype='<f8')
        need(np.isfinite(state).all() and not self.d.warning.number.any(),'physics warning')
        return sha(state.tobytes())

    def joints(self):
        return [round(float(v)*1e6) for v in self.d.qpos[self.address]]

    def contacts(self):
        touched,support = 0,set()
        for a,b in self.d.contact.geom[:self.d.ncon]:
            for x,y in ((a,b),(b,a)):
                u,v = self.geom[x],self.geom[y]
                if u==5 and 0<=v<=4:
                    touched |= (1,16,2,4,8)[v]
                if u==1 and v<0 and self.m.body_weldid[self.m.geom_bodyid[y]]==0:
                    support.add(int(y))
        return touched,support

    def signal(self):
        import numpy as np
        d = self.d
        shift = np.linalg.norm(d.xpos[self.butter]-self.x0)
        turn = np.degrees(2*np.arccos(np.clip(abs(d.xquat[self.butter]@self.rot),0,1)))
        touched,support = self.contacts()
        return self.joints()+[round(float(shift)*1e6),round(float(turn)*1000),touched,
                              int(bool(self.support&support)),int(self.env.env._check_success())]


def commands(m,arm):
    import numpy as np
    from run213 import base,osc,NEUTRAL
    if arm=='idle':
        for _ in range(task.TICKS):
            yield np.asarray(NEUTRAL,dtype='<f4')
        return
    handle = m.d.geom_xpos[m.handle].copy()
    side = m.job['side']
    high = handle + np.array([0.,-.080*side,.145])
    # 155's closing path aims at zero. Shift its target, not the simulated drawer joint.
    adjusted = float(m.d.qpos[m.address[0]])+m.job['goal_um']/1e6
    knots = osc.closing(side,handle,adjusted,high)
    knots.append((task.TICKS,*knots[-1][1:]))
    p0,t0 = base.tcp(m.env)[0],0
    for t1,p1,rotation,grip in knots:
        for t in range(t0+1,t1+1):
            point = p0+(p1-p0)*((t-t0)/(t1-t0))
            yield osc.command((point,rotation,grip),base.tcp(m.env))
        p0,t0 = p1,t1


def execute(folder,index,arm,key,token):
    import numpy as np
    from run213 import engine
    import vla_diag_pair_runtime as rt
    need(folder.name==key==read(folder/'issued.spent'),'wrong key')
    job,text = task.generate(index,int(arm=='ten'))
    path = folder/'input.bddl'
    if token is None:
        put(path,text.encode())
    else:
        need(read(folder/'replay.spent')==token,'unauthorized replay')
        raw = (folder/'applied.bin').read_bytes()
        need(sha(raw)==token['commands'],'private tape mismatch')
        tape = np.frombuffer(raw,dtype='<f4').reshape(280,7)
    need(sha(path.read_bytes())==job['bddl'],'bad BDDL')
    env = engine(path,job['seed'])
    try:
        m = Drawer(env,job)
        if token is None:
            screen = rt.sim.pictures(m,m.start)
            output = commands(m,arm)
        else:
            output = iter(tape)
        states,signals,contacts,applied = [],[],sha256(),[]
        t0 = clock()
        for t in range(1,task.TICKS+1):
            u = next(output)
            need(u.shape==(7,) and u.dtype==np.float32 and np.isfinite(u).all() and np.abs(u).max()<=1 and
                 clock()-t0<task.WALL,'wrong action or expiry')
            applied.append(u.tobytes())
            env.env.step(u.copy())
            d = m.d
            need(abs((float(d.time)-m.time)*20-t)<1e-6,'missing simulated tick')
            states.append(m.state())
            signals.append(m.signal())
            for a in (d.qpos[m.address],d.xpos[m.butter],d.xquat[m.butter],d.contact.geom[:d.ncon],
                      d.contact.pos[:d.ncon],d.contact.dist[:d.ncon]):
                contacts.update(a.nbytes.to_bytes(8,'little'))
                contacts.update(a.tobytes())
        elapsed = clock()-t0
        need(0<elapsed<task.WALL,'expired')
        data = b''.join(applied)
        motion = dict(key=key,start=digest(m.start),signals=signals,states=digest(states),raw=contacts.hexdigest(),
                      commands=sha(data),sim_us=round((float(m.d.time)-m.time)*1e6))
        if token is None:
            put(folder/'applied.bin',data)
            return dict(screen=screen,motion=motion,wall_ns=elapsed)
        need(digest(motion)==token['motion'] and data==raw,'independent physical replay mismatch')
        return dict(replayed=digest(motion),replay_ns=elapsed)
    finally:
        env.close()


def fresh(p,ticket,store):
    resources(store)
    root = store/('aperture-'+digest(ticket))
    phase = ticket['phase']
    keys = [k for i in ticket['groups'] for k in p['groups'][i]['keys']]
    need(not store.is_relative_to(ROOT) and store.is_dir() and not root.exists() and
         all(not (store/k).exists() and not (store/k).is_symlink() for k in keys) and
         all(not (HERE/(phase+f)).exists() for f in ('.json.gz','.seal.json')), 'spent, interrupted or invalid root')
    return root


def run(p,ticket,store):
    import vla_diag_pair_runtime as rt
    root = fresh(p,ticket,store)
    os.environ.update(rt.sim.platform.environment(store))
    for k in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','ATLAS_POLICY_DEVICE'):
        os.environ.pop(k,None)
    rt.sim.profile()
    opts = dict(max_workers=1,mp_context=mp.get_context('spawn'),initializer=rt.sim.initialize,
                initargs=(root,rt.sim.locked()))
    rt.reserve(store,root.name)
    save(root/'issued.spent',ticket)
    doc = dict(release=digest(ticket),groups=[])
    with ProcessPoolExecutor(**opts) as model, ProcessPoolExecutor(**opts) as verifier:
        for i in ticket['groups']:
            units = []
            for arm,key in zip(plan.ARMS,p['groups'][i]['keys'],strict=True):
                resources(store)
                need(all(source(ROOT/name)==pin for name,pin in p['sources'].items()),'source drift')
                folder = rt.reserve(store,key)
                save(folder/'issued.spent',key)
                args = folder,i,arm,key
                print('issued',i,arm,flush=True)
                one,m = model.submit(rt.once,p['host'],execute,*args,None).result()
                save(folder/'measured.json',m)
                token = dict(motion=digest(m['motion']),commands=m['motion']['commands'])
                resources(store)
                save(folder/'replay.spent',token)
                two,v = verifier.submit(rt.once,p['host'],execute,*args,token).result()
                need(one!=two,'shared replay process')
                unit = dict(m,**v)
                save(folder/'verified.json',unit)
                units.append(unit)
                print('verified',i,arm,flush=True)
            doc['groups'].append(units)
    result = plan.assess(p,ticket['phase'],doc)
    save(root/'evidence.json',doc)
    save(root/'result.json',result)
    print('complete',digest(doc))


def publish(p,ticket,store):
    root = store/('aperture-'+digest(ticket))
    phase = ticket['phase']
    doc = read(root/'evidence.json')
    report = plan.assess(p,phase,doc)
    need(ticket==read(root/'issued.spent') and report==read(root/'result.json'),'batch mismatch')
    for i,units in zip(ticket['groups'],doc['groups'],strict=True):
        spec = p['groups'][i]
        for j,(key,u) in enumerate(zip(spec['keys'],units,strict=True)):
            folder = store/key
            m = u['motion']
            need(read(folder/'issued.spent')==key and read(folder/'verified.json')==u and
                 read(folder/'measured.json')=={k:u[k] for k in ('motion','screen','wall_ns')} and
                 read(folder/'replay.spent')==dict(motion=digest(m),commands=m['commands']) and
                 sha((folder/'input.bddl').read_bytes())==spec['bddl'][int(j==1)] and
                 sha((folder/'applied.bin').read_bytes())==m['commands'], 'changed private original')
    put(HERE/(phase+'.json.gz'),gzip.compress((canonical(doc)+'\n').encode('ascii'),mtime=0))
    save(HERE/(phase+'.seal.json'),dict(evidence=digest(doc),report=digest(report)))
    print('published',digest(plan.check(p,phase)))


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--store',type=Path,required=True)
    cli.add_argument('--pin',required=True)
    how = cli.add_mutually_exclusive_group(required=True)
    for action in ('preflight','issue','publish'):
        how.add_argument('--'+action,choices=plan.PHASES)
    args = cli.parse_args()
    p = plan.locked()
    phase = args.preflight or args.issue or args.publish
    ticket = plan.release(p,phase)
    store = args.store.resolve(strict=True)
    need(digest(ticket)==args.pin and ticket==read(HERE/(phase+'.release.json')),'invalid release pin')
    if args.preflight:
        fresh(p,ticket,store)
        print('unissued',len(ticket['groups'])*3,'phase',phase,digest(ticket))
    elif args.issue:
        run(p,ticket,store)
    else:
        publish(p,ticket,store)
