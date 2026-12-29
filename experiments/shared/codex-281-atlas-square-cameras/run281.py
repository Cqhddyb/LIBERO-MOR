"""Acquire the registered software-only views once. Verification never starts a simulator."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
import gc
from importlib.metadata import version
import multiprocessing
import os
from pathlib import Path
import sys
import traceback
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan281 as plan
from plan281 import cpu,source,encode,sha,read,need
from run270 import save
import vla_diag_atlas_rgbd as sensor
import vla_diag_atlas_square_views as check


@lru_cache(None)
def registry():
    jobs,lead,stamp = plan.verified()
    need(stamp==check.PLAN and lead==[0,1,2,3] and sensor.CAMERAS==check.CAMERAS,'changed pilot or profile')
    return jobs,lead


def order(phase,pilot):
    roster,lead = registry()
    need(phase in ('pilot','rest') and ((phase=='pilot' and pilot is None) or
         (phase=='rest' and check.valid(pilot))),'wrong phase')
    ids = lead if phase=='pilot' else [k for k in sorted(roster) if k not in lead]
    return dict(phase=phase,plan=check.PLAN,pilot=pilot,ids=ids,
                tickets=check.pin([check.ticket(j) for k in ids for j in roster[k]]))


def preflight():
    need(all(os.environ.get(k)==v for k,v in dict(CUDA_VISIBLE_DEVICES='',PYOPENGL_PLATFORM='egl',
         MUJOCO_GL='egl',LIBGL_ALWAYS_SOFTWARE='1',GALLIUM_DRIVER='llvmpipe',LP_NUM_THREADS='1',
         __EGL_VENDOR_LIBRARY_FILENAMES='/usr/share/glvnd/egl_vendor.d/50_mesa.json',
         OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1').items()),'software-only profile')
    need(not {'torch','libero','mujoco','robosuite'}&set(sys.modules),'preloaded simulation')
    need({k:version(k) for k in cpu.g.prior()['stack']}==cpu.g.prior()['stack'] and plan.high_assets()==124,
         'runtime mismatch')
    source.w.geo.jaw.verify_robot()
    need(plan.source.plan.native()==read(source.HERE/'native.json') and
         source.p.native()==read(source.p.HERE/'native.json'),'native grammar drift')
    jobs,lead = registry()
    need(not {'torch','libero','mujoco','robosuite'}&set(sys.modules),'unexpected runtime')
    print('READY',check.PLAN,len(lead),len(jobs),sum(map(len,jobs.values())),flush=True)


def initialize():
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'mujoco' not in sys.modules and
         'MUJOCO_EGL_DEVICE_ID' not in os.environ,'preselected renderer')
    sensor.software_device()
    registry()


def pixel_counts(mask,data_type,owners):
    # mujoco.Renderer has channel order (ID, object type), unlike sim.render.
    need(mask.shape==(256,256,2) and mask.dtype==np.int32 and owners.ndim==1,'segmentation format')
    need(owners.dtype==np.int32 and np.all((owners>=-1)&(owners<5)),'invalid ownership')
    ids = mask[:,:,0][mask[:,:,1]==data_type]
    need(ids.size and min(ids)>=0 and max(ids)<owners.size,'bad geom id')
    selected = owners[ids]
    return np.bincount(selected[selected>=0],minlength=5).tolist()


def front_mask(env,scene,renderer):
    import mujoco as mj
    model = env.sim.model._model
    roots = [int(env.env.obj_body_id[o+'_1']) for o in scene.objects]
    need(len(set(roots))==5 and min(roots)>0,'ownership roots')
    owners = np.full(model.nbody,-1,dtype=np.int32)
    for k in range(1,model.nbody):
        owners[k] = roots.index(k) if k in roots else owners[model.body_parentid[k]]
    renderer.enable_segmentation_rendering()
    try:
        mask = renderer.render().copy()
    finally:
        renderer.disable_segmentation_rendering()
    lookup = owners[model.geom_bodyid]
    need(int(mj.mjtObj.mjOBJ_GEOM)==5,'MuJoCo geometry tag drift')
    return mask,lookup,pixel_counts(mask,5,lookup)


def sample(env,scene,renderer):
    views,arrays = {},{}
    for camera in sensor.CAMERAS:
        obs = sensor.observe(env,camera,renderer)
        views[camera] = sensor.measure(obs)
        arrays.update({camera+'_'+k:v for k,v in obs.items()})
        if camera=='agentview':
            mask,lookup,counts = front_mask(env,scene,renderer)
            arrays['mask'] = mask
            arrays['owners'] = lookup
    return dict(views=views,pixels=counts,mask=sha(mask.tobytes())),arrays


def readback(folder,job):
    need(not (folder/'error.txt').exists() and read(folder/'ticket.json')==check.ticket(job),'ticket drift')
    r = read(folder/'receipt.json')
    check.validate(job,r)
    with np.load(folder/'private.npz',allow_pickle=False) as z:
        need(set(z.files)=={'mask','owners'}|{c+'_'+k for c in sensor.CAMERAS for k in sensor.FIELDS},'private fields')
        need(sha(z['mask'].tobytes())==r['first']['mask'] and
             pixel_counts(z['mask'],5,z['owners'])==r['first']['pixels'],'private mask mismatch')
        for c in sensor.CAMERAS:
            view = {k:z[c+'_'+k] for k in sensor.FIELDS}
            sensor.validate(view)
            need({k:sha(a.tobytes()) for k,a in view.items()}==r['first']['views'][c]['fields'],'private sensor mismatch')
    return r


def execute(args):
    import mujoco as mj
    root,slot,k = args
    j = registry()[0][slot][k]
    folder = root/j['key']
    folder.mkdir()
    save(folder/'ticket.json',check.ticket(j))
    env = None
    try:
        env,scene,reset = source.handover(j,folder,False)
        def state():
            return sha(np.asarray(env.get_sim_state(),dtype='<f8').tobytes())
        boundary = state()
        need(boundary==j['end'],'boundary mismatch')
        m = env.sim.model._model
        m.vis.quality.offsamples = 0
        with mj.Renderer(m,height=256,width=256) as renderer:
            a,raw = sample(env,scene,renderer)
            need(state()==j['end'],'first read advanced state')
            b,repeat = sample(env,scene,renderer)
            need(state()==j['end'] and set(raw)==set(repeat) and all(raw[n].tobytes()==repeat[n].tobytes()
                 for n in raw),'repeated acquisition drift')
        record = dict(ticket=check.ticket(j),reset=reset,trace=j['trace'],end=boundary,after=state(),
                      samples=int(m.vis.quality.offsamples),engine='mesa-llvmpipe',first=a,second=b)
        check.validate(j,record)
        with (folder/'private.npz').open('xb') as out:
            np.savez(out,**raw)
        save(folder/'receipt.json',record)
        need(encode(record)==encode(readback(folder,j)),'receipt drift')
        return record
    except BaseException:
        with (folder/'error.txt').open('x',encoding='utf8') as stream:
            stream.write(traceback.format_exc())
        raise
    finally:
        if env is not None:
            env.close()
        del env
        gc.collect()


def inspect(root,assignment):
    session = root/assignment['phase']
    need(read(session/'assigned.json')==assignment==read(root.parent/(assignment['phase']+'.permit')),
         'schedule drift')
    rows = []
    for slot in assignment['ids']:
        jobs = registry()[0][slot]
        block = [readback(root/j['key'],j) for j in jobs]
        check.group(jobs,block)
        rows.extend(block)
    need(encode(rows)==encode(read(session/'records.json')) and check.pin(rows)==read(session/'complete.json'),
         'incomplete records')
    return rows


def run(root,phase,pilot,permit):
    preflight()
    need(root.is_absolute() and root==root.resolve() and root.name=='captures','unsafe root')
    grant = order(phase,pilot)
    need(permit==check.pin(grant)==check.pin(read(root.parent/(phase+'.permit'))),'wrong authorization')
    if phase=='pilot':
        root.mkdir()
    else:
        need(check.pin(inspect(root,order('pilot',None)))==pilot,'wrong prior seal')
    session = root/phase
    session.mkdir()
    save(session/'assigned.json',grant)
    need(cpu.g.configure(session)==cpu.g.prior()['stack'],'stack changed')
    slots = grant['ids']
    roster = registry()[0]
    need(not any((root/j['key']).exists() or (root/j['key']).is_symlink() for s in slots for j in roster[s]),'prior ticket')
    results = []
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn'),initializer=initialize) as pool:
        for slot in slots:
            rows = list(pool.map(execute,[(root,slot,k) for k in range(4)]))
            check.group(roster[slot],rows)
            results.extend(rows)
            print('VERIFIED',slot,len(results),flush=True)
    for slot in slots:
        for j in roster[slot]:
            readback(root/j['key'],j)
    save(session/'records.json',results)
    save(session/'complete.json',check.pin(results))
    print('SEALED',phase,len(results),check.pin(results),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=('preflight','pilot','rest'))
    parser.add_argument('--root',type=Path)
    parser.add_argument('--pilot')
    parser.add_argument('--permit')
    args = parser.parse_args()
    if args.phase=='preflight':
        need(not (args.root or args.pilot or args.permit),'preflight only')
        preflight()
    else:
        run(args.root,args.phase,args.pilot,args.permit)
