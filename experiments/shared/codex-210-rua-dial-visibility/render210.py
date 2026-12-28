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


def replay(root,i,tape):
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
        audit.check(i,doc,(out/'triple.rgb').read_bytes())
        save(out/'verified.json',doc)
        return doc
    finally:
        env.close()


def run(root,roots,pin):
    need(set(roots)=={208,209} and all(not root.is_relative_to(d) and not d.is_relative_to(root)
         for d in roots.values()) and roots[208]!=roots[209],'archive overlap')
    pilot = pin is None
    earlier = [] if pilot else read(HERE/'pilot.json',pin)
    if not pilot:
        audit.report(earlier,True)
    need(audit.locked()==PLAN and not (HERE/'rest.json').exists() and not (pilot and (HERE/'pilot.json').exists()),
         'changed or sealed stage')
    ids = list(range(3) if pilot else range(3,12))
    tapes = {i:inputs(i,roots) for i in ids}
    root.mkdir(parents=True)
    save(root/'assignment.json',dict(plan=PLAN,pilot=pin,indices=ids))
    base.initialize(root)
    rows = []
    for i in ids:
        rows.append(replay(root,i,tapes[i]))
        print('verified',i,sha(encode(rows[-1])),flush=True)
    doc = audit.report(earlier+rows,pilot)
    save(root/'views.json',rows)
    audit.display(doc)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('root',type=Path)
    for k in ('a','b'):
        ap.add_argument('--'+k,type=Path,required=True)
    phase = ap.add_mutually_exclusive_group(required=True)
    phase.add_argument('--pilot',action='store_true')
    phase.add_argument('--pin')
    args = ap.parse_args()
    run(args.root.resolve(),{208:args.a.resolve(strict=True),209:args.b.resolve(strict=True)},args.pin)
