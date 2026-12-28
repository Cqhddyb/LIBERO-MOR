"""Inspect archived actions on software GL. No policy, new physical branch, or controller call."""
import argparse
import os
from pathlib import Path

import numpy as np

import card210 as audit
from card210 import HERE, TICKS, encode, lamp, need, read, save, sha, sources
import run208 as base

PLAN = 'a59959f800086a41c1c7ad2cdbd340bafa8df7e499851363f18a5e7b8c69a114'


def inputs(index,roots):
    meta,job,text,reset,motion = sources()[index]
    src = roots[meta['study']]/meta['key']
    need(read(src/'attempt.json')==meta['key']==read(src/'replay.lock') and
         read(src/'replayed.json')==meta['motion'] and (src/'task.bddl').read_bytes()==text.encode() and
         encode(read(src/'primary.json')['motion'])==encode(motion),'archive origin mismatch')
    tape = np.load(src/'actions.npy',allow_pickle=False)
    base.validate(tape)
    need(base.action_hash(tape)==motion['commands'] and base.action_hash(tape[:280])==motion['prefix']['commands'],
         'not the verified command history')
    return tape


def observe(m,renderer,t,file):
    prior = m.measure()
    sites = m.m.site_group.copy()
    alphas = m.m.site_rgba.copy()
    name = m.stove.object_properties['vis_site_names']['burner'][0]
    need(name==lamp.SITE,'unexpected fixture site')
    alpha = float(alphas[m.m.site(name).id,3])
    views = {}
    for camera in lamp.CAMERAS:
        pictures = [lamp.capture(m.m,m.d,renderer,camera,lamp.PROFILES[i]) for i in (0,1,0)]
        views[camera] = lamp.compare(*pictures)
        for image in pictures:
            file.write(image.tobytes())
    need(np.array_equal(m.m.site_group,sites) and np.array_equal(m.m.site_rgba,alphas) and
         m.measure()==prior,'render modified the simulator or indicator')
    return dict(tick=t,truth=prior[-1],alpha=alpha,views=views)


FIRST = '5aced546d9a5dd46717701ec4ef380c86038e008b0b233120ff48656032596fe'


def first_bytes(old):
    need(encode(read(old/'assignment.json'))==encode(dict(plan=PLAN,pilot=None,indices=[0,1,2])) and
         read(old/'0/read.json')==sources()[0][0] and not any((old/v).exists() for v in
         ('views.json','0/verified.json','1','2')),'not the original interrupted pilot')
    raw = (old/'0/triple.rgb').read_bytes()
    need(len(raw)==3538944 and sha(raw)==FIRST,'changed first capture')
    return raw


def capture_record(root,i,tape):
    """Collect a candidate; this does not issue a verified receipt."""
    import mujoco as mj
    from OpenGL import GL
    meta,job,text,expected,motion = sources()[i]
    out = root/str(i)
    out.mkdir()
    save(out/'read.json',meta)
    path = out/'task.bddl'
    with path.open('xb') as f:
        f.write(text.encode())
    env = base.engine(path,job['seed'])
    try:
        base.g.seed(job['seed'])
        obs = env.env.reset()
        m = base.Monitor(env,job)
        _,reset = m.handover(obs)
        need(encode(reset)==encode(expected),'changed neutral handover')
        m.m.vis.quality.offsamples = 0
        frames = []
        with mj.Renderer(m.m,height=256,width=256) as renderer, (out/'triple.rgb').open('xb') as stream:
            renderer._gl_context.make_current()
            need(b'llvmpipe' in (GL.glGetString(GL.GL_RENDERER) or b''),'software GL required')
            frames.append(observe(m,renderer,0,stream))
            for t,u in enumerate(tape,1):
                m.advance(u)
                if t in TICKS:
                    frames.append(observe(m,renderer,t,stream))
        observed = m.evidence(reset)[1]
        need(encode(observed)==encode(motion),'replay differs from original')
        doc = dict(source=meta,replay=sha(encode(observed)),frames=frames)
        save(out/'candidate.json',doc)
        raw = (out/'triple.rgb').read_bytes()
        return doc,raw
    finally:
        env.close()


def replay(root,i,tape,original=None):
    doc,raw = capture_record(root,i,tape)
    frames,out = doc['frames'],root/str(i)
    if original is not None:
        need(i==0 and raw==original and sha(raw)==FIRST,'source RGB mismatch')
        print('read-only confirmation',sha(raw),[(f['tick'],f['truth'],f['alpha']) for f in frames],flush=True)
    audit.check(i,doc,raw)
    save(out/'verified.json',doc)
    return doc


def diagnose(root,roots,old):
    # No sample registration. Authorization covers only the interrupted read, not the other two arms.
    need(audit.locked()==PLAN and not any((HERE/q).exists() for q in ('pilot.json','rest.json','rejected.json')),
         'diagnostic closed')
    need(all(not root.is_relative_to(q) and not q.is_relative_to(root) for q in (old,*roots.values())),
         'diagnostic overlaps an archive')
    original = first_bytes(old)
    tape = inputs(0,roots)
    root.mkdir(parents=True)
    save(root/'diagnosis.json',dict(plan=PLAN,original=sha(original),slot=0))
    base.initialize(root)
    replay(root,0,tape,original)


def run(root,roots,pin):
    need(set(roots)=={208,209} and all(not root.is_relative_to(d) and not d.is_relative_to(root)
         for d in roots.values()) and roots[208]!=roots[209],'archive overlap')
    need(pin is not None and not (HERE/'rejected.json').exists(),'original pilot closed')
    earlier = read(HERE/'pilot.json',pin)
    audit.report(earlier,True)
    need(audit.locked()==PLAN and not (HERE/'rest.json').exists(),'changed or sealed stage')
    ids = list(range(3,12))
    tapes = {i:inputs(i,roots) for i in ids}
    root.mkdir(parents=True)
    save(root/'assignment.json',dict(plan=PLAN,pilot=pin,indices=ids))
    base.initialize(root)
    rows = []
    for i in ids:
        rows.append(replay(root,i,tapes[i]))
        print('verified',i,sha(encode(rows[-1])),flush=True)
    doc = audit.report(earlier+rows)
    save(root/'views.json',rows)
    audit.display(doc)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    for k in ('a','b'):
        ap.add_argument('--'+k,type=Path,required=True)
    phase = ap.add_mutually_exclusive_group(required=True)
    phase.add_argument('--diagnose',type=Path)
    phase.add_argument('--pin')
    args = ap.parse_args()
    roots = {208:args.a.resolve(strict=True),209:args.b.resolve(strict=True)}
    if args.diagnose:
        diagnose(args.root.resolve(),roots,args.diagnose.resolve(strict=True))
    else:
        run(args.root.resolve(),roots,args.pin)
