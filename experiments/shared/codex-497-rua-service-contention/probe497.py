"""Trusted Windows calibration worker. Only a synthetic slider; never import a participant."""
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
import ctypes
import multiprocessing as mp
import os
from pathlib import Path
import sys
from time import perf_counter_ns as clock, sleep

sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'scripts'))
import vla_diag_rua_service_queue as q
from vla_diag_rua_parallel_clock import (
    KIT, STAGES, NAMES, TEXT, N, Epoch, Slider, digest, sha, source, save, need, jitter, receiver,
)


def guard(stops):
    need(not any(os.path.lexists(k) for k in stops), 'stopped')
    info = (ctypes.c_uint64*8)()
    info[0] = ctypes.sizeof(info)
    need(ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)) and info[2] > 8*2**30,
         'insufficient physical headroom')


def setup(stops, ready, burst, slots):
    global STOPS, READY, BURST, SLOTS
    STOPS, READY, BURST, SLOTS = stops, ready, burst, slots


def pause(duration):
    until = clock()+duration
    while (left:=until-clock())>0:
        sleep(left/1e9)


def gated(ask, packet, cut, base, lane, calls):
    """One record per upper invocation. The receiver thread never sees the semaphore."""
    j = len(calls)
    slot = lane % len(SLOTS)
    lock = SLOTS[slot]
    c = dict(packet=sha(packet), slot=slot)
    def meet():
        c['join'] = clock()-base
        BURST.wait(timeout=5)
        c['leave'] = clock()-base
    if j == q.GATE and lane:
        meet()
    c['queued'] = clock()-base
    need(lock.acquire(timeout=6), 'service slot unavailable')
    try:
        c['acquired'] = clock()-base
        if j != q.GATE:
            c['join'] = c['leave'] = c['acquired']
        elif not lane:
            meet()
        duration = q.span(lane,j)
        c['delay'] = clock()-base
        if duration:
            pause(duration)
        c['resume'] = clock()-base if duration else c['delay']
        c['invoke'] = clock()-base
        result = ask(packet,cut)
        c['reply'] = clock()-base
    finally:
        c['released'] = clock()-base
        lock.release()
    calls.append(c)
    return result


def one(lane, base):
    guard(STOPS)
    import mujoco as mj
    from vla_diag_pair_runtime import Cameras, peer
    from vla_diag_rua_physical_clock import Views
    need(mj.__version__=='3.4.0', 'unexpected simulator version')
    unit = Slider(lane)
    initial = dict(end=unit.state())
    with mj.Renderer(unit.model,height=256,width=256) as r:
        ref = Cameras(unit,r,initial)
        for name in NAMES:
            ref.capture(name)
    captures, calls = [], []
    received = dict(upper=[],skill=[])

    class LocalViews(Views):
        def read(self,frame):
            guard(STOPS)
            if lane == 0 and frame == 0:
                pause(q.bench.WAIT_NS)
            captures.append(frame)
            return super().read(frame)

    def bind(role, ask):
        def call(packet, cut):
            if role == 'upper':
                response = gated(ask,packet,cut,base,lane,calls)
            else:
                if lane == 2 and not received[role]:
                    pause(q.bench.WAIT_NS)
                response = ask(packet,cut)
            received[role].append(sha(packet))
            return response
        return call

    with ExitStack() as stack:
        views = LocalViews(stack,unit.model,unit.geom,initial,ref.screen)
        workers = []
        for role in ('upper','skill'):
            path = KIT/(role+'.py')
            workers.append(bind(role,stack.enter_context(peer(path,source(path),20))))
        stack.enter_context(jitter.resolution())
        timer = Epoch(stack.enter_context(jitter.Timer()),base)
        guard(STOPS)
        READY.wait(timeout=60)
        try:
            trace,tape,_,_ = receiver.run(timer,views,unit.d,unit.obs(),TEXT,unit.advance,*workers)
        except receiver.Miss as miss:
            return dict(stage=STAGES[lane],origin_ns=timer.origin,miss=miss.receipt),None
    need(len(unit.states)==N+1,'incomplete physics')
    return (dict(stage=STAGES[lane], origin_ns=timer.origin, trace=trace, screen=ref.screen,
                 received=received, captures=captures, states=digest(unit.states), calls=calls),tape)


def measure(stops, slots):
    ctx = mp.get_context('spawn')
    locks = [ctx.BoundedSemaphore(1) for _ in range(slots)]
    init = (stops, ctx.Barrier(3), ctx.Barrier(3), locks)
    base = clock()
    items, tapes = [], []
    with ProcessPoolExecutor(max_workers=3,mp_context=ctx,initializer=setup,initargs=init) as pool:
        jobs = [pool.submit(one,i,base) for i in range(3)]
        for i,job in enumerate(jobs):
            try:
                item,tape = job.result(timeout=210)
            except Exception as error:
                item,tape = q.bench.failed(i,error),None
            items.append(item)
            tapes.append(tape)
    for i,tape in enumerate(tapes):
        if tape is not None:
            guard(stops)
            try:
                q.bench.reference(i,items[i],tape)
            except Exception as error:
                items[i] = q.bench.failed(i,error)
    return dict(slots=slots,instances=items,contract=q.bench.contract())


def run(root,stop,pin):
    need(sys.platform=='win32' and sys.version.split()[0]=='3.10.22' and sys.flags.isolated and
         sys.flags.dont_write_bytecode and not sys.flags.no_site, 'use the Windows CPU profile with -B -I')
    os.environ.update(CUDA_VISIBLE_DEVICES='',MUJOCO_GL='glfw',OPENBLAS_NUM_THREADS='1',
                      OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    root,stop = root.absolute(),stop.absolute()
    stops = [stop,root/'STOP',root.parent/'STOP',q.KIT/'STOP',q.SCRIPTS.parent/'.cache/STOP']
    guard(stops)
    plan = q.contract()
    need(digest(plan)==pin and stop.parent.is_dir() and not os.path.lexists(root),'bad deployment')
    root.mkdir()
    save(root/'plan.spent',plan)
    arms = []
    for slots in q.PROFILES:
        guard(stops)
        need(digest(q.contract())==pin, 'runtime drift')
        save(root/f'{slots}.spent',pin)
        print('started capacity',slots,flush=True)
        data = measure(stops,slots)
        save(root/f'{slots}.json',data)
        q.arm(data,slots)
        arms.append(data)
        print('verified capacity',slots,flush=True)
    guard(stops)
    doc = dict(arms=arms,plan=plan)
    q.verify(doc)
    save(root/'complete.json',doc)
    return doc
