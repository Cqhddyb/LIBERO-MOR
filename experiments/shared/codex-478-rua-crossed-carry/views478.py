"""Organizer code for eight new development resets. Never look at evaluation images or commands."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fit478 import (HERE, ROOT, ACTORS, TRAIN, carry, check, digest, need, read, read_tape, save,
                    sha, source, task, train_actor, valid)
import control475 as control
import vla_diag_pair_runtime as rt


def identities(p):
    return ['development-'+digest(p)] + [e[k] for e in p['development'] for k in ('view','reset')]


def validate_screen(d, screen):
    s = screen['start']
    line = s['line_um']
    task.axis(line,0)
    need(d['index'] in TRAIN and d['seed']==478000+d['index'] and
         d['slot']==int(line[1]<0) and abs(line[1])>200000 and abs(line[0])<20000 and
         not s['contact'] and s['surface'] and 0<=s['shift_um']<=5000 and 0<=s['angle_mdeg']<=5000,
         'unstable development pose or wrong side')
    need(set(screen)=={'start','rgb','mask','pixels'} and set(screen['rgb'])==set(rt.sim.VIEWS) and
         len(set(screen['rgb'].values()))==2 and all(valid(k) for k in [s['reset'],s['end'],screen['mask'],
         *screen['rgb'].values()]) and len(screen['pixels'])==3 and min(screen['pixels'][:2])>=12 and
         sum(screen['pixels'])<=65536, 'incomplete development view')


def image(f,d):
    import mujoco as mj
    import numpy as np
    from run213 import engine
    need(d['index'] in TRAIN and f.name==d['view']==read(f/'issued.spent') and
         d['seed']==478000+d['index'] and read(f.parent/d['reset']/'owner')==d['view'],'not permitted')
    job, text = task.generate(d['index'],0)
    job.update(seed=d['seed'],request=d['view'])
    path = f/'input.bddl'
    control.lift.put(path,text.encode())
    need(sha(path.read_bytes())==job['bddl']==d['bddl'],'wrong training specification')
    env = engine(path,d['seed'])
    try:
        carry.ref.ref.check_spec(job,env.env.parsed_problem)
        need(not env.env.use_camera_obs,'unexpected camera')
        m,start,_ = control.monitor(env,job)
        with mj.Renderer(m.m,height=256,width=256) as renderer:
            cameras = rt.Cameras(m,renderer,start)
            for name in rt.sim.VIEWS:
                rgb = cameras.capture(name)
                need(rgb.shape==(256,256,3) and rgb.dtype==np.uint8 and rgb.std()>1,'invalid camera')
                if name=='agentview':
                    control.lift.put(f/'front.bin',rgb.tobytes())
            validate_screen(d,cameras.screen)
            return cameras.screen
    finally:
        env.close()


def tapes(store, p):
    need(tuple(d['index'] for d in p['development'])==TRAIN, 'not the development set')
    return {c['key']:read_tape(store,c) for d in p['development'] for c in d['controls']}


def refit(store, p, cat):
    frames, views = {}, []
    resets = {s['screen']['start']['reset'] for s in cat['starts']}
    seen = {s['screen']['rgb']['agentview'] for s in cat['starts']}
    for d in p['development']:
        f = store/d['view']
        need(f.resolve(strict=True)==f and read(f/'issued.spent')==f.name==read(store/d['reset']/'owner') and
             sha((f/'input.bddl').read_bytes())==d['bddl'], 'unbound view')
        screen = read(f/'verified.json')
        validate_screen(d,screen)
        raw = (f/'front.bin').read_bytes()
        need(len(raw)==256*256*3 and sha(raw)==screen['rgb']['agentview'] and sha(raw) not in seen and
             screen['start']['reset'] not in resets, 'duplicate or changed source')
        resets.add(screen['start']['reset'])
        seen.add(sha(raw))
        frames[f.name] = raw
        views.append(dict(key=f.name,screen=digest(screen),front=sha(raw),reset=screen['start']['reset']))
    data, info = train_actor(p, frames, tapes(store,p))
    return data,dict(info,views=views)


def capture(store, cat, authorization, guard):
    p = check(cat)
    need(store.is_absolute() and store.resolve(strict=True)==store and not store.is_relative_to(ROOT) and
         authorization['training']==digest(p) and authorization['keys']==digest(identities(p)), 'wrong view release')
    rt.sim.profile()
    guard()
    need(len(tapes(store,p))==32,'incomplete development actions')
    root = rt.reserve(store,identities(p)[0])
    save(root/'issued.spent',authorization)
    lane = control.Lane(store,root,carry.ref.locked())
    try:
        for d in p['development']:
            worker = lane.admit('view')
            guard()
            need(all(source(HERE/k)==v for k,v in p['sources'].items()), 'source drift')
            f = rt.reserve(store,d['view'])
            save(f/'issued.spent',f.name)
            save(rt.reserve(store,d['reset'])/'owner',f.name)
            print('reserved view',d['index'],flush=True)
            _, screen = worker.submit(rt.once,rt.host_pin(),image,f,d).result(timeout=240)
            validate_screen(d,screen)
            save(f/'verified.json',screen)
            print('verified view',d['index'],flush=True)
    finally:
        lane.close()
    guard()
    need(check(cat)==p,'development plan changed')
    data,info = refit(store,p,cat)
    dest = rt.reserve(root,'actor')
    for k in ACTORS:
        control.lift.put(dest/k,(HERE/k).read_bytes().replace(b'\r\n',b'\n'))
        need(source(dest/k)==p['sources'][k],'actor changed')
    control.lift.put(dest/'actor.bin',data)
    need(sha((dest/'actor.bin').read_bytes())==info['config'],'changed asset')
    save(root/'fit.json',info)
    return digest(info)
