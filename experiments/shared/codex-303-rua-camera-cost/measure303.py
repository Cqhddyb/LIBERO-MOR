"""Read only the 16 development tapes. Four fresh resets per tape. Never start a worker."""
from concurrent.futures import ProcessPoolExecutor
import gc
import multiprocessing
import os
from pathlib import Path
import sys
from time import perf_counter_ns as clock
from unittest.mock import patch
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parent/'codex-300-rua-live-split'),str(HERE.parents[2]/'scripts')]
from audit303 import need,pin,check_parent,plan,validate,report
from vla_diag_rua_render_session import RenderSession
import physical300 as ph
from physical300 import api,r

PLAN = 'a5395e7fa1bd1efbb5719e4880e987e4d563379143b2e1bd16906736e4229f91'


def material(dev,i):
    need(dev.name=='dev' and dev.resolve(strict=True)==dev and 0<=i<16,'development only')
    ref = check_parent(r.read(dev/'records.json'))[i]
    path = dev/str(i)
    proof = r.read(path/'proof.json')
    tape = np.load(path/'actions.npy',allow_pickle=False)
    need(ref==r.read(path/'verified.json') and pin(proof)==ref['physical'] and
         tape.shape==(840,7) and tape.dtype==np.dtype('<f4') and
         [ph.h.sha(tape[:k].tobytes()) for k in (280,560,840)]==proof['commands'],'different private source')
    return ref,tape,proof


def sequence(i,root,dev,source):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ.get('LIBERO_CONFIG_PATH')==str(root/'config')
         and os.environ.get('LIBGL_ALWAYS_SOFTWARE')=='1' and 'torch' not in sys.modules,'not CPU-only')
    import mujoco as mj
    ref,tape,proof = material(dev,i)
    register,doc = ref['registration'],ref['receipt']
    _,ticket,job,src,prefix = ph.job(source,i)
    out = []
    for mode in plan()['orders'][i]:
        folder = root/f'{i}-{mode}'
        folder.mkdir()
        r.save(folder/'issued.json',dict(plan=PLAN,position=i,mode=mode))
        env,layout = r.original.handover(job,src,True)
        try:
            scene = r.original.vocabulary(layout,job['goal'])
            model = env.sim.model._model
            start_time = env.sim.data._data.time

            def create():
                model.vis.quality.offsamples = 0
                return mj.Renderer(model,height=256,width=256)

            def render(renderer):
                raw = r.frames.images(env,renderer)
                r.frames.colors(raw)
                return tuple(raw[c+'_color'].tobytes() for c in r.frames.sensor.CAMERAS)

            def capture(current):
                index = len(camera.calls)
                need(current is env and index<2,'unexpected capture')
                decision = doc['decisions'][index]
                end = doc['returns'][index]['end']
                origin = api.origin(end,decision['grant'])

                def live():
                    elapsed = round((env.sim.data._data.time-start_time)*1e6)
                    need(r.frames.state(env)==end['state'] and elapsed==end['sim_us'],'moved during read')
                    return origin
                return camera.read(api.camera.Commitment(origin,tuple(decision['rgb'])),live)

            start = clock()
            with RenderSession(register['session'],create,render,persistent=mode>=2,share=bool(mode%2)) as camera:
                # The replay and adjudicator stay identical. Scope the sensor to this process and this reset.
                with patch.object(ph,'capture',capture):
                    replay = ph.replay(env,scene,ticket,prefix,tape,register,doc,proof)
            row = dict(position=i,mode=mode,calls=camera.calls,close_ns=camera.close_ns,
                       wall_ns=clock()-start,replay=replay)
            validate(i,mode,row,ref)
            r.save(folder/'done.json',row)
            out.append(row)
        finally:
            env.close()
        del env
        gc.collect()
    return out


def main(root,dev,source,permit):
    need(permit==PLAN==pin(plan()) and root.name=='measure' and root.resolve()==root and source.name=='trials'
         and source.resolve(strict=True)==source and not root.exists(),'registration or path')
    parent = check_parent(r.read(dev/'records.json'))
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ['LIBGL_ALWAYS_SOFTWARE']=='1','CPU only')
    root.mkdir()
    r.save(root/'order.json',plan())
    need(r.cpu.g.configure(root)==r.cpu.g.prior()['stack'],'runtime')
    results = []
    with ProcessPoolExecutor(max_workers=4,mp_context=multiprocessing.get_context('spawn'),
                             initializer=r.frames.swap.old.initialize) as pool:
        for base in range(0,16,4):
            tasks = [pool.submit(sequence,i,root,dev,source) for i in range(base,base+4)]
            results.extend(t.result(timeout=600) for t in tasks)
            print('COMPLETE',len(results),flush=True)
    info = report(results,parent)
    r.save(root/'measurements.json',results)
    r.save(root/'card.json',info)
    print('SEALED',pin(results),pin(info),flush=True)


if __name__=='__main__':
    root,dev,source,permit = sys.argv[1:]
    main(Path(root),Path(dev),Path(source),permit)
