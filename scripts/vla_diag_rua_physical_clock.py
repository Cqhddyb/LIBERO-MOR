"""Continuous physics on one thread; frozen render scenes and policy IPC on the GLFW owner."""
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import ExitStack
from pathlib import Path
from queue import SimpleQueue
import sys
from time import perf_counter_ns as clock, sleep
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vla_diag_rua_tick_audit import N, STEP, LIMIT, SPAN, VERSION, audit, need, sha
from vla_diag_pair_host import digest, canonical
from vla_diag_pair_runtime import wire, sim
from vla_diag_rua_deadline import CommandWindow
from vla_diag_rua_hybrid import INPUTS
from vla_diag_rua_open_control import observe
from vla_diag_rua_stream_clock import slot, START_GRIP


class Views:
    """One MjvScene per camera. The reader never calls update_scene or receives live MjData."""
    def __init__(self, stack, model, owners, start, expected):
        import mujoco as mj
        need(mj.__version__ == '3.4.0' and sim.VIEWS == ('agentview', 'robot0_eye_in_hand'), 'wrong renderer')
        self.renderers = [stack.enter_context(mj.Renderer(model, height=256, width=256)) for _ in sim.VIEWS]
        self.owners = np.asarray(owners).copy()
        self.screen = dict(start=start, rgb={})
        self.expected = expected
        self.pending = None

    def freeze(self, data, frame):
        need(self.pending is None, 'scene still in use')
        for renderer, camera in zip(self.renderers, sim.VIEWS, strict=True):
            renderer.update_scene(data, camera=camera)
        self.pending = frame

    def read(self, frame):
        import mujoco as mj
        need(self.pending == frame, 'unbound snapshot')
        images = []
        for name, renderer in zip(sim.VIEWS, self.renderers, strict=True):
            rgb = renderer.render()
            images.append(rgb)
            if frame == 0:
                need(rgb.std() > 1, 'blank first RGB')
                self.screen['rgb'][name] = sha(rgb.tobytes())
                if name == 'agentview':
                    renderer.enable_segmentation_rendering()
                    mask = renderer.render()
                    renderer.disable_segmentation_rendering()
                    need(mask.shape == (256,256,2) and mask.dtype == np.int32, 'wrong segmentation')
                    ids = mask[:,:,0][mask[:,:,1] == int(mj.mjtObj.mjOBJ_GEOM)]
                    need(ids.size and ids.min() >= 0 and ids.max() < len(self.owners), 'invalid geometry')
                    who = self.owners[ids]
                    self.screen.update(mask=sha(mask.tobytes()), pixels=[int((who==i).sum()) for i in range(3)])
        if frame == 0:
            need(canonical(self.screen) == canonical(self.expected), 'initial screen mismatch; no policy call')
        self.pending = None
        return images


def answer(views, instruction, state, row, upper, skill, h, origin):
    """No privilege-bearing objects leave the host. Never forward a late delegation."""
    row['render'] = clock()-origin
    images = views.read(row['frame'])
    row['images'] = clock()-origin
    packet = observe(instruction, {**state, **dict(zip(INPUTS[:2], images, strict=True))})
    raw = wire(packet)
    row.update(packet=sha(raw), front=sha(packet.front), wrist=sha(packet.wrist), state=sha(packet.state))
    a = b = 0
    block = None
    start = clock()-origin
    if start < SPAN:
        block, a = upper(raw, origin+LIMIT)
        end = clock()-origin
        need(block is not None or skill is not None, 'unexpected delegation')
        who = 'direct' if block is not None else 'expired'
    else:
        end, who = start, 'unasked'
    second = clock()-origin
    if who == 'expired' and second < SPAN:
        block, b = skill(raw, origin+LIMIT)
        finish, who = clock()-origin, 'skill'
    else:
        finish = second
    selected = b''
    if who in ('skill', 'direct'):
        need(type(block) is np.ndarray and block.dtype == np.float32 and block.shape == (h,7) and
             np.isfinite(block).all() and np.abs(block).max() <= 1, 'invalid action or recursive delegation')
        selected = block.astype('<f4',copy=False).tobytes()
    row.update(writer=who, upper=start, answer=end, upper_ns=a, skill=second, result=finish, skill_ns=b,
               selected=sha(selected), ready=clock()-origin)
    return selected, raw


def drive(initial, instruction, advance, freeze, queue, h):
    raw, samples, writes, confirmed, rows, proposals, packets = initial, [], [], [], [], [], []

    def receive(cmd):
        nonlocal raw
        due = (len(samples)+1)*STEP
        need(cmd.shape == (7,) and cmd.dtype == np.float32, 'unexpected control format')
        data = cmd.astype('<f4',copy=False).tobytes()
        while (delay := origin+due-clock()) > 0:
            sleep(delay/1e9)
        at = clock()-origin
        need(due <= at < due+STEP, f'host missed write {len(samples)+1} by {at-due} ns; no catch-up')
        raw = advance(cmd.copy())
        end = clock()-origin
        need(at < end < due+STEP, f'host missed confirmation {len(samples)+1}: {end-due} ns from due')
        writes.append(at)
        confirmed.append(end)
        samples.append(data)
        return raw

    def deliver(writer, data):
        first, n = host.tick, len(data)//28
        lease = host.issue(writer, n, frame=first)
        receipt = host.submit(lease, np.frombuffer(data, '<f4').reshape(n,7).tolist())
        need(receipt['status'] == 'completed' and not receipt['wall_reached'] and receipt['executed'] == n and
             host.tick == first+n == len(writes) and host.status(lease) == receipt and
             b''.join(samples[first:]) == data, 'changed or incomplete physical delivery')

    try:
        host = CommandWindow(instruction, raw, receive, budget=N, wall_ns=LIMIT, clock=clock)
        origin = clock()
        while host.tick < N:
            frame = host.tick
            row = dict(frame=frame, snapshot=clock()-origin)
            need(row['snapshot'] < (frame+1)*STEP, 'snapshot missed next deadline')
            state = {key:np.array(raw[key],copy=True) for key in INPUTS[2:]}
            freeze(frame)
            row['frozen'] = clock()-origin
            future = Future()
            queue.put((future, state, row, origin))
            seen = None
            while host.tick < N:
                target = (host.tick+1)*STEP
                if seen is None:
                    while not future.done() and (left := origin+target-clock()) > 0:
                        wait([future], timeout=left/1e9)
                    if future.done():
                        block, packet = future.result()
                        seen = clock()-origin
                if seen is not None and seen <= target:
                    break
                # Host-generated hold uses the sole non-skill channel, never counted as a policy write.
                deliver('direct', bytes(24)+(samples[-1][-4:] if samples else START_GRIP))
            if host.tick == N:
                loop = clock()-origin
                if seen is None:
                    block, packet = future.result()
                    seen = clock()-origin
            first, n = slot(frame, seen, h)
            need(host.tick == first and (not n or row['writer'] in ('skill','direct')), 'invalid receipt window')
            prefix = block[:28*n]
            if n:
                deliver(row['writer'], prefix)
                loop = clock()-origin
            proposals.append(block)
            packets.append(packet)
            row.update(seen=seen, first=first, count=n, applied=sha(prefix))
            rows.append(row)
        drained = clock()-origin
        tape = b''.join(samples)
        trace = dict(version=VERSION, rows=rows, commands=sha(tape), grants=host.grants, writes_ns=writes,
                     confirmed_ns=confirmed, loop_ns=loop, drained_ns=drained)
        return trace, tape, proposals, packets
    finally:
        queue.put(None)


def run(views, data, initial, instruction, advance, upper, skill=None, h=20):
    """Trusted host only. Returned tape, packets and proposals are private, not public report fields."""
    need(type(h) is int and 1 <= h <= 20 and N % h == 0, 'invalid horizon')
    queue = SimpleQueue()
    with ThreadPoolExecutor(max_workers=1) as pool:
        live = pool.submit(drive, initial, instruction, advance, lambda frame:views.freeze(data,frame), queue, h)
        while (item := queue.get()) is not None:
            pending, state, row, origin = item
            try:
                reply = answer(views, instruction, state, row, upper, skill, h, origin)
            except BaseException as exc:
                pending.set_exception(exc)
                break
            pending.set_result(reply)
        trace, tape, proposals, packets = live.result()
    trace.update(screen=digest(views.screen))
    audit(trace, h, skill is not None, tape=tape, proposals=proposals)
    return trace, tape, proposals, packets
