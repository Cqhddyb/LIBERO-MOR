"""Record a tick-280 view pair and the equal-time hold. Never renew a previously measured hold."""
import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys

import numpy as np

import plan201 as panel
from plan201 import anchor, check, encode, host, images, need, old, read, save, sha, task, ticket
import run197 as runner
from run197 import admission, configure, gate, prior, sim, verify_assets

PLAN = '71d1ed38cb69be3c8bf88875a9f623e58862459f530d35d879ac3db032e2a933'


def history(folder,i):
    m = anchor(i)
    key = m['parent']
    d = folder/key
    need(read(d/'replay.json')==dict(key=key,digest=m['receipt']) and
         read(d/'receipt.json')['result']['replay']==m['receipt'],'missing source replay')
    tape = np.load(d/'actions.npy',allow_pickle=False)
    need(tape.shape==(280,7) and tape.dtype==np.float32 and np.isfinite(tape).all() and np.max(abs(tape))<=1 and
         host.digest(tape)==m['prefix']['commands'],'wrong physical history')
    return tape


def first_input(obs,text):
    # Only the original policy packet is hashed, never the full privileged observation.
    spec = gate.contract(gate.adapter.INTERFACE)
    keys = sim.channels(spec)
    need(len(keys)==5 and spec['uses_language'],'unexpected observation profile')
    public = {k:obs[k] for k in keys}
    public['instruction'] = text
    return sha(gate.packet(public,spec))


def capture(path,obs,views,text):
    rgb = [sha(x.tobytes()) for x in views]
    raw = np.stack(views).tobytes()
    images.images(raw,dict(rgb=rgb))
    need(len(set(rgb))==2,'ambiguous camera pair')
    with (path/'pair.rgb').open('xb') as f:
        f.write(raw)
    return dict(rgb=rgb,first_input=first_input(obs,text))


def views_only(env,t,m,tape,path):
    need(m['prior_hold'] is not None and m['prior_return'] is None,'not a sensor-only replay')
    doc = observe_prefix(env,t,m,tape,path)
    return dict(doc,prior_motion=old.existing()[m['prior_hold']]['replay'])


def observe_prefix(env,t,m,tape,path):
    """Read only the original 280 commands. No continuation or inference."""
    states = []
    def state():
        return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
    for action in tape:
        obs,_,_,_ = env.env.step(action.copy())
        sim.check_sim_healthy(env)
        states.append(state())
    need(len(states)==280 and m['prefix']==dict(commands=host.digest(tape),states=sha(encode(states)),end=state()),
         'different trajectory')
    views = [np.flipud(env.sim.render(width=256,height=256,camera_name=c)).copy() for c in admission.camera.VIEWS]
    doc = capture(path,obs,views,t.prompt)
    need(state()==states[-1],'capture moved world')
    return dict(doc,prefix=m['prefix'])


def replay(root,i):
    tag = ticket(i)
    need(tag['mode']=='hold','a sensor-only replay has no new motion')
    d = root/tag['key']
    t,h,m = task(i)
    raw = read(d/'primary.json')
    images.images((d/'pair.rgb').read_bytes(),raw)
    runner.replay_motion(d,tag,dict(branch='hold'),dict(m,rgb=raw['rgb']),t,h,chunk=10)


def audit_child(main,root,i):
    env = dict(os.environ,CUDA_VISIBLE_DEVICES='')
    for k in ('MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','ATLAS_MOLMO','ATLAS_TBD','ATLAS_QWEN','ATLAS_TBD_SOURCE'):
        env.pop(k,None)
    subprocess.run([sys.executable,'-B',str(Path(main).resolve()),'--replay',str(root),'--slot',str(i)],
                   timeout=240,env=env,check=True)


def inspect(root,i):
    tag = ticket(i)
    path = root/tag['key']
    doc = read(path/'receipt.json')
    need(read(path/'attempt.json')==tag,'missing reservation')
    images.images((path/'pair.rgb').read_bytes(),doc)
    if tag['mode']=='hold':
        need(read(path/'replay.lock')==tag['key'] and read(path/'replay.json')==dict(key=tag['key'],digest=doc['replay']),
             'independent replay missing')
    else:
        need(not any((path/f).exists() for f in ('actions.npy','primary.json','replay.lock','replay.json')),
             'unexpected motion during camera-only check')
    check(i,doc)
    return doc


def issue(root,i,tape,gpu,egl):
    t,h,m = task(i)
    tag = ticket(i)
    need(images.exclusive(gpu) and host.digest(tape)==m['prefix']['commands'],'busy device or history mismatch')
    path = root/tag['key']
    path.mkdir()
    save(path/'attempt.json',tag)
    env = admission.handover(t,path,egl,h)
    try:
        if tag['mode']=='views_only':
            doc = views_only(env,t,m,tape,path)
        else:
            published = {}
            def publish(obs,views):
                published.update(capture(path,obs,views,t.prompt))
            applied,doc = runner.control(env,t,None,tape,dict(branch='hold'),m,publish=publish)
            need(doc['rgb']==published['rgb'],'publication drift')
            doc.update(published)
    finally:
        env.close()
        del env
        gc.collect()
    if tag['mode']=='hold':
        with (path/'actions.npy').open('xb') as f:
            np.save(f,applied,allow_pickle=False)
        save(path/'primary.json',doc)
        audit_child(__file__,root,i)
        doc.pop('private')
        doc['replay'] = sha(encode(doc['physical']))
    doc.update(ticket=tag,exclusive_at_end=images.exclusive(gpu))
    save(path/'receipt.json',doc)
    inspect(root,i)
    print('VERIFIED',i,tag['mode'],sha(encode(doc)),flush=True)


def authorize(root,s,pilot):
    ids = panel.slots(s)
    need(panel.locked()[1]==PLAN,'wrong roster')
    if s<0:
        need(not root.exists() and pilot is None,'pilot already attempted')
    else:
        first = [inspect(root,i) for i in panel.slots(-1)]
        need(pilot and sha(encode(first))==pilot==read(root/'session--1/complete.json') and
             encode(read(root/'session--1/receipts.json'))==encode(first),'changed pilot')
    need(all(not (root/ticket(j)['key']).exists() for j in ids),'issued or unresolved trial')
    return ids


def run(args):
    root = args.run.resolve()
    sources = {k:getattr(args,k).resolve(strict=True) for k in panel.POLICIES}
    need(all(not root.is_relative_to(d) and not d.is_relative_to(root) for d in sources.values()),'source overlap')
    ids = authorize(root,args.shard,args.pilot)
    root.mkdir(exist_ok=args.shard!=-1)
    session = root/f'session-{args.shard}'
    session.mkdir()
    need(configure(session)==prior()['stack'] and verify_assets()==124,'asset or stack drift')
    tapes = {i:history(sources[anchor(i)['source']],i) for i in ids}
    save(session/'assigned.json',dict(roster=PLAN,slots=ids))
    with runner.base.sim.exclusive_device(args.gpu) as egl:
        for i in ids:
            issue(root,i,tapes[i],args.gpu,egl)
    docs = [inspect(root,i) for i in ids]
    save(session/'receipts.json',docs)
    pin = sha(encode(docs))
    save(session/'complete.json',pin)
    print('VERIFIED SHARD',args.shard,len(ids),pin,flush=True)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run',type=Path)
    mode.add_argument('--replay',type=Path)
    for name in panel.POLICIES:
        ap.add_argument('--'+name,type=Path)
    ap.add_argument('--slot',type=int)
    ap.add_argument('--gpu',type=int)
    ap.add_argument('--shard',type=int,choices=range(-1,panel.SHARDS))
    ap.add_argument('--pilot')
    args = ap.parse_args()
    if args.replay:
        replay(args.replay.resolve(),args.slot)
    else:
        run(args)
