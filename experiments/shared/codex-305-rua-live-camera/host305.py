"""Serial software host. The replay process still uses the unmodified per-read renderer."""
from concurrent.futures import ProcessPoolExecutor
import gc
import json
import multiprocessing as mp
import os
import sys

from vla_diag_rua_fresh import v1, api, h, need, pin, wire, freeze
from capture305 import FreshPair, verify_camera
import host301 as old
from host301 import r, host, np


def live(root, plan, i, pipe):
    folder = root/'trials'/str(i)
    env = None
    try:
        q, _, job = old.inputs(i)
        start = root/'rebuilt'/str(i//2)
        prefix = old.read_tape(start)
        need(prefix.shape == (280, 7) and prefix.dtype == np.dtype('<f4') and h.sha(prefix.tobytes()) == q['prefix']
             and os.environ.get('CUDA_VISIBLE_DEVICES') == '' and 'torch' not in sys.modules and
             os.environ['LIBERO_CONFIG_PATH'] == str(root/'config'), 'wrong prefix or process')
        folder.mkdir()
        wire.save(folder/'issued.json', dict(plan=pin(plan), ticket=pin(q)))
        t0 = h.clock()
        env, scene = r.original.handover(job, start, True)
        sim = old.NewParticipant(env, r.original.vocabulary(scene, job['goal']), prefix, q, plan)

        def factory():
            import mujoco as mj
            model = env.sim.model._model
            model.vis.quality.offsamples = 0
            return mj.Renderer(model, height=256, width=256)

        def render(renderer):
            raw = r.frames.images(env, renderer)
            r.frames.colors(raw)
            images = tuple(raw[c+'_color'].tobytes() for c in r.frames.sensor.CAMERAS)
            if len(sim.actions) == 280:
                need(sim.states[-1] == q['handback'] and list(map(h.sha, images)) == q['rgb'], 'unknown first pair')
            return images

        with FreshPair(sim, factory, render) as camera:
            sim.capture = camera.capture
            reset = h.clock()-t0
            doc = api.run(folder, sim.registration, sim, host.relay(pipe))
        elapsed = h.clock()-t0
        tape, physical = sim.finish(doc)
        row = dict(index=i, registration=sim.registration, receipt=doc, reset_ns=reset, elapsed_ns=elapsed,
                   physical=pin(physical), camera=camera.evidence())
        verify_camera(row)
        old.save_tape(folder, tape)
        wire.save(folder/'proof.json', physical)
        wire.save(folder/'primary.json', row)
        pipe.send_bytes(b'')
        return i
    except BaseException:
        pipe.send_bytes(b'failed')
        raise
    finally:
        pipe.close()
        if env is not None:
            env.close()
        gc.collect()


def run(root, plan, worker):
    need(os.environ.get('CUDA_VISIBLE_DEVICES') == '' and os.getenv('GALLIUM_DRIVER') == 'llvmpipe'
         and os.getenv('LIBGL_ALWAYS_SOFTWARE') == '1' and os.getenv('MUJOCO_GL') == 'egl'
         and not os.environ.get('MUJOCO_EGL_DEVICE_ID') and not {'mujoco','torch','libero'} & set(sys.modules),
         'start a fresh software-only process')
    need(root.resolve(strict=True) == root and pin(old.ph.roster()) == plan['roster'], 'wrong roster')
    identity = None if plan['panel'] == 'selftest' else plan['identity']
    need(freeze(plan['panel'], identity, worker) == plan, 'different participant')
    wire.save(root/'spent.json', pin(plan))
    need(r.cpu.g.configure(root) == r.cpu.g.prior()['stack'], 'different physics stack')
    (root/'rebuilt').mkdir()
    (root/'trials').mkdir()
    ctx = mp.get_context('spawn')

    def pool():
        return ProcessPoolExecutor(max_workers=1, mp_context=ctx, initializer=r.frames.swap.old.initialize)

    ids = plan['ids']
    with pool() as builder:
        for i in ids[::2]:
            value = builder.submit(old.rebuild, root/'rebuilt'/str(i//2), i).result()
            need(value == old.ph.roster()[i]['prefix'] == old.ph.roster()[i+1]['prefix'], 'wrong prefix')
    print('Rebuilt', len(ids)//2, 'controlled prefixes', flush=True)
    argv = [str(worker)] if worker else [sys.executable, '-B', '-I', '-S', str(v1.HERE/'selftest301.py')]
    seen = set()
    need(freeze(plan['panel'], identity, worker) == plan, 'participant changed before launch')
    with wire.worker(argv, plan['timeout_s']) as ask, pool() as active:
        def deliver(index, packet):
            line = ask(packet)
            value = wire.parse_reply(line, v1.read_next_question(packet))
            need(value in (*api.VALUES, 'INVALID') and line == wire.encode(json.loads(line))+b'\n', 'invalid reply')
            return line
        for i in ids:
            left, right = ctx.Pipe()
            with left, right:
                result = active.submit(live, root, plan, i, right)
                host.bridge({i:left}, deliver, seen)
                need(result.result() == i, 'wrong simulation')
            print('Delivered', i, flush=True)
    with pool() as judge:
        rows = [judge.submit(old.trial, root, plan, i, None).result() for i in ids]
    need(sum(len(row['receipt']['decisions']) for row in rows) == len(seen), 'missing responses')
    for row in rows:
        verify_camera(row)
    wire.save(root/'ledger.json', dict(plan=plan, records=rows, digest=pin(rows)))
    print('Replayed', len(rows), 'positions:', pin(rows), flush=True)
