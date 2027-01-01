"""Three independent continuous-clock slider sentinels. No tasks, weights or policy scores."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from contextlib import ExitStack
from hashlib import sha256
from itertools import combinations
import multiprocessing as mp
import os
from pathlib import Path
import struct
import sys
from time import perf_counter_ns as clock, sleep

SCRIPTS = Path(__file__).resolve().parent
SHARED = SCRIPTS.parent/'experiments/shared'
KIT = SHARED/'codex-435-rua-parallel-clock'
sys.path[:0] = [str(SCRIPTS), str(SHARED/'codex-430-rua-physical-clock')]
import fixture430
import vla_diag_rua_timed_receiver as receiver
import vla_diag_rua_host_jitter as jitter
from vla_diag_pair_host import canonical, digest, need, read, save, sha, source, valid
from vla_diag_rua_tick_audit import N, STEP, audit, integer

STAGES = ('render', 'upper', 'skill')
COLORS = ('.9 .1 0 1', '0 .9 .1 1', '.1 0 .9 1')
TEXT = 'Parallel slider calibration.'
WAIT_NS = 140_000_000
NAMES = ('agentview','robot0_eye_in_hand')


def geometry(lane):
    need(fixture430.XML.count(COLORS[0]) == 1, 'geometry drift')
    return fixture430.XML.replace(COLORS[0], COLORS[lane])


def contract():
    files = [Path(__file__), Path(fixture430.__file__), KIT/'upper.py', KIT/'skill.py']
    files.extend(SCRIPTS/('vla_diag_'+s+'.py') for s in ('pair_worker','pair_runtime','rua_tick_audit',
                 'rua_physical_clock','rua_timed_receiver','rua_host_jitter','rua_deadline','rua_open_control'))
    return dict(version='parallel-slider-v1', geometry=[sha(geometry(i).encode()) for i in range(3)],
                sources={f.name:source(f) for f in files}, instruction=sha(TEXT.encode()),
                delay_ns=WAIT_NS, ticks=N, step_ns=STEP, tasks=0, policy_score=None)


def expected(row, index):
    """Independent, no NumPy: recover each worker's 20x7 response from its packet commitment."""
    role = row['writer']
    selected = 'direct' if index % 4 == 1 else 'skill'
    if role in ('expired','unasked'):
        need(not row['count'] and (role == 'unasked' or selected == 'skill'), 'missing or misrouted writer')
        return b''
    need(role == selected, 'wrong worker')
    prefix = role.encode() + bytes.fromhex(row['packet'])
    result = bytearray()
    for j in range(20):
        x = sha256(prefix+bytes([j])).digest()
        a = (512 if role == 'skill' else -256) + x[0] - 128
        result.extend(struct.pack('<7f', a/2048, *[(v-128)/256 for v in x[1:7]]))
    return bytes(result)


def check_trace(lane, item):
    trace, screen = item['trace'], item['screen']
    rows = trace['rows']
    need(len(rows) and trace['screen']==digest(screen) and
         [rows[0][k] for k in ('front','wrist')]==[screen['rgb'][k] for k in NAMES], 'wrong first screen')
    need(valid(item['states']) and item['states']==item['replay_states'], 'fresh state sequence mismatch')
    views = [[r[k] for k in ('frame','packet','front','wrist','state')] for r in rows]
    need(canonical(views)==canonical(item['reference']), 'stale or foreign camera, packet or state')
    need(item['captures']==[r['frame'] for r in rows], 'repeated or missing camera pair')
    for who in ('upper','skill'):
        packets = [r['packet'] for r in rows if (r['writer']!='unasked' if who=='upper' else r['writer']=='skill')]
        need(packets == item['received'][who], 'worker did not acknowledge its observations')
    blocks, tape = [], bytearray()
    for j, row in enumerate(rows):
        block = expected(row, j)
        blocks.append(block)
        need(integer(row['first']) and integer(row['count']) and row['first']<=N and row['count']<=20,
             'bad command range')
        while len(tape) < row['first']*28:
            tape.extend(bytes(24)+(tape[-4:] if tape else struct.pack('<f', -1.)))
        tape.extend(block[:28*row['count']])
    stats = audit(trace, 20, True, tape=bytes(tape), proposals=blocks)
    need(stats['returns'] and stats['direct'] and stats['skill'], 'both workers must reach the actuator')
    start, stop = (('render','images'),('upper','answer'),('skill','result'))[lane]
    a,b = rows[0][start],rows[0][stop]
    triggered = sum(a <= t*STEP < b for t in range(1,rows[0]['first']+1))
    need(b-a >= WAIT_NS and triggered >= 2 and stats['pending'][start] >= triggered, 'missing delay')
    return dict(stage=start, first_stall_ticks=triggered, snapshots=len(rows),
                verified_frames=2*len(views), verified_states=N+1,
                **{k:stats[k] for k in ('direct','skill','holds','pending','returns','next_tick',
                   'shared_images','min_slack_ns','max_write_lag_ns','clipped','max_action_age_ns')})


def overlap(items):
    intervals = [[(one['origin_ns']+a, one['origin_ns']+b)
                  for a,b in zip(one['trace']['writes_ns'],one['trace']['confirmed_ns'],strict=True)]
                 for one in items]
    lo,hi = max(xs[0][0] for xs in intervals), min(xs[-1][1] for xs in intervals)
    inside = [sum(lo<=a<b<=hi for a,b in xs) for xs in intervals]
    return dict(overlap_ns=max(0,hi-lo), complete_intervals=inside,
                passed=hi-lo>=13_000_000_000 and min(inside)>=250)


def verify(doc):
    need(canonical(doc['contract'])==canonical(contract()) and len(doc['instances'])==3, 'wrong manifest')
    parts, good = [], []
    items = doc['instances']
    for lane, item in enumerate(items):
        need(item['stage']==STAGES[lane] and integer(item['origin_ns']), 'wrong instance')
        if 'miss' in item:
            need(set(item)=={'stage','origin_ns','miss'}, 'cannot score a failed host')
            parts.append(dict(stage=item['stage'], failure=receiver.validate_miss(item['miss'])))
        elif 'error' in item:
            need(set(item)=={'stage','origin_ns','error'} and valid(item['error']), 'bad terminal error')
            parts.append(item)
        else:
            parts.append(check_trace(lane,item))
            good.append(item)
    for a,b in combinations(good,2):
        for key in ('packet','front','wrist'):
            need({r[key] for r in a['trace']['rows']}.isdisjoint(r[key] for r in b['trace']['rows']),
                 'indistinguishable packets or cameras across instances')
    common = overlap(items) if len(good)==3 else None
    return dict(passed=common is not None and common['passed'], overlap=common,
                instances=parts, completed=len(good), task_count=0, policy_score=None)


class Epoch:
    """Map a receiver's first absolute deadline onto the shared parent clock."""
    def __init__(self, timer, base):
        self.timer, self.base = timer, base
        self.origin = None

    def until(self, due, pending=None):
        if self.origin is None:
            need(pending is not None, 'missing first observation')
            self.origin = due - STEP - self.base
        self.timer.until(due, pending)


class Slider:
    geom = [0,1]

    def __init__(self, lane):
        import mujoco as mj
        self.mj = mj
        self.model = mj.MjModel.from_xml_string(geometry(lane))
        self.d = mj.MjData(self.model)
        mj.mj_forward(self.model, self.d)
        self.states = [self.state()]

    def state(self):
        return sha(self.d.qpos.tobytes()+self.d.qvel.tobytes()+struct.pack('<d',self.d.time))

    def obs(self):
        import numpy as np
        return dict(robot0_eef_pos=np.array([self.d.qpos[0],0.,1.]), robot0_eef_quat=np.array([0.,0.,0.,1.]),
                    robot0_gripper_qpos=np.zeros(2))

    def advance(self, cmd):
        self.d.ctrl[0] = cmd[0]
        self.mj.mj_step(self.model, self.d, nstep=25)
        need(not self.d.warning.number.any() and abs(self.d.time*20-len(self.states))<1e-6, 'wrong physical tick')
        self.states.append(self.state())
        return self.obs()


def init(barrier):
    global READY
    READY = barrier


def one(lane, base):
    import mujoco as mj
    from vla_diag_pair_runtime import Cameras, peer
    from vla_diag_rua_physical_clock import Views
    unit = Slider(lane)
    initial = dict(end=unit.state())
    with mj.Renderer(unit.model, height=256, width=256) as r:
        ref = Cameras(unit, r, initial)
        for name in NAMES:
            ref.capture(name)
    captures = []
    received = dict(upper=[],skill=[])

    def delay():
        until = clock()+WAIT_NS
        while (left:=until-clock())>0:
            sleep(left/1e9)

    class Delayed(Views):
        def read(self, frame):
            if lane == 0 and frame == 0:
                delay()
            captures.append(frame)
            return super().read(frame)

    def bind(role, ask):
        def call(packet, cut):
            if STAGES[lane] == role and not received[role]:
                delay()
            result = ask(packet, cut)
            received[role].append(sha(packet))  # peer checked the nonce and full-packet echo
            return result
        return call

    with ExitStack() as stack:
        views = Delayed(stack,unit.model,unit.geom,initial,ref.screen)
        peers = []
        for who in ('upper','skill'):
            path = KIT/(who+'.py')
            peers.append(bind(who,stack.enter_context(peer(path, source(path), 20))))
        stack.enter_context(jitter.resolution())
        timer = Epoch(stack.enter_context(jitter.Timer()), base)
        READY.wait(timeout=60)
        try:
            trace,tape,_,_ = receiver.run(timer,views,unit.d,unit.obs(),TEXT,unit.advance,*peers)
        except receiver.Miss as miss:
            return dict(stage=STAGES[lane], origin_ns=timer.origin, miss=miss.receipt), None
    need(len(unit.states)==N+1, 'incomplete physics')
    return dict(stage=STAGES[lane], origin_ns=timer.origin, trace=trace, screen=ref.screen,
                received=received, captures=captures, states=digest(unit.states)), tape


def reference(lane, item, tape):
    """After all live workers have exited, redraw serially in a new simulation in the parent."""
    import mujoco as mj
    unit = Slider(lane)
    need(len(tape)==N*28 and sha(tape)==item['trace']['commands'], 'altered physical stream')
    wanted = {r['frame'] for r in item['trace']['rows']}
    refs = []
    header = len(TEXT.encode()).to_bytes(4,'little') + TEXT.encode()
    with mj.Renderer(unit.model,height=256,width=256) as r:
        for frame, cmd in enumerate(struct.iter_unpack('<7f', tape)):
            if frame in wanted:
                images = []
                for name in NAMES:
                    r.update_scene(unit.d,camera=name)
                    images.append(r.render().tobytes())
                state = struct.pack('<9f', unit.d.qpos[0],0,1,0,0,0,1,0,0)
                refs.append([frame,sha(header+b''.join(images)+state),sha(images[0]),sha(images[1]),sha(state)])
            unit.advance(cmd)
    item.update(reference=refs,replay_states=digest(unit.states))


def failed(lane, error):
    # Never publish paths, raw packets, process identifiers or partial scores.
    print(STAGES[lane],type(error).__name__,file=sys.stderr)
    return dict(stage=STAGES[lane], origin_ns=0, error=sha(str(error).encode()))


def run():
    need(sys.platform=='win32' and sys.version.split()[0]=='3.10.22' and sys.flags.isolated
         and sys.flags.dont_write_bytecode, 'use the registered Windows CPU runtime with -B -I')
    os.environ.update(CUDA_VISIBLE_DEVICES='', MUJOCO_GL='glfw', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                      MKL_NUM_THREADS='1')
    ctx = mp.get_context('spawn')
    barrier = ctx.Barrier(3)
    base = clock()
    items, tapes = [], []
    design = contract()
    with ProcessPoolExecutor(max_workers=3,mp_context=ctx,initializer=init,initargs=(barrier,)) as pool:
        jobs = [pool.submit(one,i,base) for i in range(3)]
        for i,job in enumerate(jobs):
            try:
                item,tape = job.result()
            except Exception as error:
                item,tape = failed(i,error),None
            items.append(item)
            tapes.append(tape)
    for i,tape in enumerate(tapes):
        if tape is not None:
            try:
                reference(i, items[i], tape)
            except Exception as error:
                items[i] = failed(i,error)
    return dict(contract=design,instances=items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--new',type=Path)
    mode.add_argument('--verify',nargs=2,metavar=('FILE','PIN'))
    args = parser.parse_args()
    if args.new:
        need(not args.new.exists() and args.new.parent.is_dir(), 'new output required')
        doc = run()
        save(args.new,doc)
    else:
        doc = read(Path(args.verify[0]))
        need(digest(doc)==args.verify[1],'wrong seal')
    print('SHA-256',digest(doc),flush=True)
    result = verify(doc)
    print(canonical(result))
    return 0 if result['passed'] else 2


if __name__=='__main__':
    sys.exit(main())
