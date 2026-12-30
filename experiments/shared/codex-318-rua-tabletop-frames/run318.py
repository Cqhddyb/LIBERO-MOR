"""Reconstruct frozen tabletop controls without cameras, then replay with software RGB.

The fresh replay uses the checked continuous tape, not a second controller call. No policy,
task registry, or privileged sensors are exposed. A failed ticket is never reissued here.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gc
from importlib.metadata import version
import multiprocessing
import os
from pathlib import Path
import sys
import traceback
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from read318 import api, inputs, order, pin, need, read, SOURCE
sys.path.insert(0,str(SOURCE))
import run267 as control
from run267 import save, sha, encode
import vla_diag_atlas_rgbd as sensor

ROSTER = '342d081ba81267c2990c5c0e6560bdd345a617fcc143e6f734eeca44e7c0eaa0'


def preflight():
    profile = dict(CUDA_VISIBLE_DEVICES='',MUJOCO_GL='egl',PYOPENGL_PLATFORM='egl',
                   __EGL_VENDOR_LIBRARY_FILENAMES='/usr/share/glvnd/egl_vendor.d/50_mesa.json',
                   LIBGL_ALWAYS_SOFTWARE='1',GALLIUM_DRIVER='llvmpipe',LP_NUM_THREADS='1',
                   OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    need(all(os.environ.get(k)==v for k,v in profile.items()) and 'MUJOCO_EGL_DEVICE_ID' not in os.environ
         and not {'torch','mujoco','libero','robosuite'}.intersection(sys.modules),'software-only clean start')
    stack = control.cpu.g.prior()['stack']
    need({k:version(k) for k in stack}==stack and control.p.old.verify_assets()==control.p.locked()[0]['assets']
         and len(control.p.old.assets())==130 and control.p.native()==read(control.cpu.HERE/'native.json')
         and control.w.geo.jaw.verify_robot() is not None,'changed engine, parser, asset or robot')
    need(control.plan.locked()[1]==control.PLAN==api.PLAN and sensor.CAMERAS==api.CAMERAS and
         sensor.SIZE==api.SIDE and pin(inputs()[0])==ROSTER,'unexpected panel')
    print('READY',ROSTER,pin(order('pilot')),flush=True)


def initialize():
    need('MUJOCO_EGL_DEVICE_ID' not in os.environ and not {'torch','mujoco','libero'}.intersection(sys.modules),
         'preloaded device')
    sensor.software_device()
    inputs()


def state(env):
    return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())


def colors(arrays):
    need(set(arrays)==set(api.CAMERAS) and all(a.shape==(256,256,3) and a.dtype==np.uint8 and a.std()>1
         for a in arrays.values()),'invalid RGB observation')
    return [sha(arrays[c].tobytes()) for c in api.CAMERAS]


def differences(images):
    def stats(a,b):
        diff = np.abs(a.astype(np.int16)-b.astype(np.int16))
        return dict(changed=int(diff.any(axis=2).sum()),abs_sum=int(diff.sum()))
    return [[stats(frame[c],images[-1][c]) for c in api.CAMERAS] for frame in images[:-1]]


def sample(env,folder,ticket,tick):
    import mujoco as mj
    def observe(renderer):
        return {c:sensor.observe(env,c,renderer)['color'] for c in api.CAMERAS}
    before = state(env)
    model = env.sim.model._model
    model.vis.quality.offsamples = 0
    with mj.Renderer(model,height=api.SIDE,width=api.SIDE) as renderer:
        a = observe(renderer)
        mid = state(env)
        b = observe(renderer)
    after = state(env)
    need(before==mid==after and all(a[c].tobytes()==b[c].tobytes() for c in api.CAMERAS),'unstable sensor')
    key = api.sample_key(ticket,tick)
    data = dict(tick=tick,capture=key,before=before,after_first=mid,after_second=after,rgb=colors(a),repeat=colors(b))
    with (folder/(key+'.npz')).open('xb') as out:
        np.savez(out,**a)
    return data,a


def validate_tape(ticket,tape):
    need(tape.shape==(560,7) and tape.dtype==np.dtype('<f4') and np.isfinite(tape).all() and
         sha(tape.tobytes())==ticket['commands'],'not the original actions')
    return sha(tape[:280].tobytes())


def replay(folder,ticket,original,tape):
    j = control.job(ticket['source'])
    env,s = control.handover(j,folder,True)
    history,views,images = [],[],[]
    try:
        step = env.env.step
        def capture(action):
            need(action.tobytes()==tape[len(history)].tobytes(),'altered action')
            result = step(action)
            history.append(state(env))
            if len(history) in api.TIMES:
                data,image = sample(env,folder,ticket,len(history))
                views.append(data)
                images.append(image)
            return result
        env.env.step = capture
        physical,used = control.episode(env,s,j['goal'],tape)
        need(used.tobytes()==tape.tobytes() and encode(physical)==encode(original),'sensor replay diverged')
        row = dict(token=ticket['token'],reconstructed=pin(original),replayed=pin(physical),
                   commands=physical['commands'],prefix=validate_tape(ticket,used),states=physical['states'],
                   views=views,delta=differences(images))
        api.verify(ticket,row,history)
        save(folder/'history.json',history)
        return row
    finally:
        env.close()


def execute(args):
    root,phase,i = args
    ticket = inputs()[0][i]
    folder = root/ticket['token']
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'torch' not in sys.modules and
         os.environ.get('LIBERO_CONFIG_PATH')==str(root/phase/'config') and not (root.parent/'STOP').exists(),
         'invalid runtime or stopped')
    folder.mkdir()
    save(folder/'ticket.json',ticket)
    try:
        j = control.job(ticket['source'])
        env,s = control.handover(j,folder,False)
        try:
            physical,tape = control.episode(env,s,j['goal'],None)
        finally:
            env.close()
        del env
        gc.collect()
        need(encode(physical)==encode(inputs()[1][ticket['source']]['physical']),'control did not reproduce 267')
        validate_tape(ticket,tape)
        with (folder/'private.npy').open('xb') as stream:
            np.save(stream,tape,allow_pickle=False)
        save(folder/'rebuilt.json',pin(physical))
        with (folder/'replay.lock').open('xb') as out:
            out.write(encode(ticket))
        row = replay(folder,ticket,physical,tape)
        save(folder/'receipt.json',row)
        return row
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as out:
            out.write(traceback.format_exc())
        raise
    finally:
        gc.collect()


def collect(root,grant):
    session = root/grant['phase']
    need(pin(read(session/'assigned.json'))==pin(grant)==pin(read(root.parent/(grant['phase']+'.permit'))),
         'assignment drift')
    rows = read(session/'records.json')
    tickets = [inputs()[0][i] for i in grant['ids']]
    api.report(tickets,rows)
    for t,r in zip(tickets,rows,strict=True):
        folder = root/t['token']
        need(folder.resolve(strict=True)==folder and not (folder/'error.txt').exists() and
             read(folder/'ticket.json')==read(folder/'replay.lock')==t and read(folder/'rebuilt.json')==t['replay']
             and pin(read(folder/'receipt.json'))==pin(r),'changed files')
        need(validate_tape(t,np.load(folder/'private.npy',allow_pickle=False))==r['prefix'],'prefix mismatch')
        api.verify(t,r,read(folder/'history.json'))
        frames = []
        for v in r['views']:
            path = folder/(v['capture']+'.npz')
            need(path.resolve(strict=True)==path,'indirect capture')
            with np.load(path,allow_pickle=False) as data:
                frames.append(dict(data))
                need(colors(frames[-1])==v['rgb'],'frame content mismatch')
        need(differences(frames)==r['delta'],'pixel counts differ')
    return pin(rows)


def run(root,phase,pilot,permit):
    preflight()
    grant = order(phase,pilot)
    need(root.name=='trials' and root.resolve()==root and pin(grant)==permit==pin(read(root.parent/(phase+'.permit')))
         and not (root.parent/'STOP').exists(),'invalid release')
    if phase=='pilot':
        root.mkdir()
    else:
        need(collect(root,order('pilot'))==pilot==read(root/'pilot/complete.json'),'wrong parent')
    session = root/phase
    session.mkdir()
    save(session/'assigned.json',grant)
    need(control.cpu.g.configure(session)==control.cpu.g.prior()['stack'],'changed runtime')
    ids = grant['ids']
    need(not any((root/inputs()[0][i]['token']).exists() for i in ids),'prior attempt')
    rows = []
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn'),
                             initializer=initialize) as pool:
        for offset in range(0,len(ids),4):
            need(not (root.parent/'STOP').exists(),'stopped')
            rows.extend(pool.map(execute,[(root,phase,i) for i in ids[offset:offset+4]]))
            print('CAPTURED',len(rows),flush=True)
    save(session/'records.json',rows)
    seal = collect(root,grant)
    need(seal==pin(rows),'different in-memory digest')
    save(session/'complete.json',seal)
    print('SEALED',phase,len(rows),seal,flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=['preflight','pilot','rest'])
    p.add_argument('--root',type=Path)
    p.add_argument('--parent')
    p.add_argument('--permit')
    a = p.parse_args()
    if a.phase=='preflight':
        preflight()
    else:
        run(a.root,a.phase,a.parent,a.permit)
