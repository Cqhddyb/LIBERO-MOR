"""Trusted in-process adapter helpers. No launch, scheduler or release is included.

Remote actors must be isolated from the lift simulator, the scene and all ledger state.
Use only on authorized simulator instances; never send these outputs to a real robot.
"""
from contextlib import contextmanager
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE),str(HERE.parents[2]/'scripts'),str(HERE.parent/'codex-459-atlas-oft-native-pairs')]
from score464 import lift, job, motion, replay_token
from vla_diag_rua_matched import Worker, H, N, pin, sha, require, encode
import vla_diag_rua_native_codec as codec


def native_oft(actor, hello, exchange):
    """For an authenticated, reset, queue-free OFT service. Never expose the RUA ticket.

    The adapter shares the exact native packet identity with the earlier OFT ledgers,
    including the native image orientation. The caller owns the live deadline watchdog.
    """
    import transport459 as wire
    plan = wire.panel.verified(wire.panel.HERE/'plan.json',wire.PLAN)
    require(actor==plan['actor'] and wire.H==H, 'wrong OFT definition')
    spec = wire.check_handshake(hello,actor)
    def prepare(snapshot,mode):
        require(mode=='motor', 'unexpected motor mode')
        front,wrist,state = snapshot.arrays()
        obs = dict(instruction=snapshot.text,agentview_image=front,robot0_eye_in_hand_image=wrist,
                   robot0_eef_pos=state[:3],robot0_eef_quat=state[3:7],robot0_gripper_qpos=state[7:])
        raw = codec.convert(obs,source=codec.RUA,target=codec.NATIVE)
        data = wire.encode(raw,spec)
        return wire.packet_id(actor,data,snapshot.text),data
    def decode(blob):
        values,ms = wire.decode(blob)
        return None,values,round(ms*1e6)
    return Worker(pin(actor),prepare,exchange,decode)


class LiftWorld:
    """One owner per world. Measure the tape a second time in Capture.step."""
    def __init__(self,initial,cameras,cap):
        self.initial,self.cameras,self.cap = initial,cameras,cap

    @property
    def tick(self):
        return len(self.cap.signals)

    @property
    def last_written(self):
        return self.cap.actions[-1]

    def capture(self,name):
        return self.cameras.capture(name)

    def step(self,command):
        return self.cap.step(command.copy())


def opener(start, role, reg, private, ledger, measured, guard):
    """Return a context-manager factory for execute, not a freestanding runner.

    `private` must be a fresh private output directory below the permanent service
    reservation. `ledger` is the *same* claim journal as for control. A failure leaves
    claims spent. The caller separately freezes, reserves and supervises both services.
    """
    import vla_diag_rua_lift_runtime as rt
    import mujoco as mj
    require(private.is_absolute() and private.resolve(strict=True)==private and private.is_dir()
            and not private.is_relative_to(lift.ref.ROOT) and not any(private.iterdir()), 'private output required')
    require(reg['screen']==pin(start['screen']) and reg['request']==start['requests'][role], 'shifted task')
    @contextmanager
    def open_world(arm,key):
        trial = job(start,role,reg,arm)
        require(key==trial['key'] and arm not in measured, 'wrong physical grant')
        guard()
        finish = ledger.claim(pin(['world-reset',key]),key,None,encode(trial))
        folder = private/key
        folder.mkdir(mode=0o700)
        lift.save(folder/'issued.spent',key)
        guard()
        with rt.scene(folder,start,trial,False) as (m,initial,obs,instruction):
            require(sha(instruction.encode())==reg['text'], 'wrong physical instruction')
            finish(encode(initial))
            cap = rt.Capture(m,H)
            with mj.Renderer(m.m,height=256,width=256) as renderer:
                cam = rt.Witness(rt.rt.Cameras(m,renderer,initial),trial,start['screen'])
                try:
                    yield LiftWorld(obs,cam,cap)
                finally:
                    if cam.receipt is not None:
                        lift.save(folder/'first.json',cam.receipt)
                require(cam.receipt['admitted'] and len(cap.signals)==N, 'partial lift')
                elapsed = round((float(m.d.time)-m.time)*1e6)
                rt.physical.put(folder/'applied.bin',b''.join(cap.actions))
                measured[arm] = dict(first=cam.receipt,blocks=cap.blocks,signals=cap.signals,
                                     sim_us=elapsed,**cap.result())
                lift.save(folder/'measured.json',measured[arm])
    return open_world


def independent(start,role,reg,arm,primary,private,ledger,submit,guard):
    """submit(folder,start,job,H,token) must call the original no-render CPU replay in a
    fresh, authenticated child, returning (child_pid, result). Do not pass primary signals.
    """
    import os
    trial = job(start,role,reg,arm)
    key = trial['key']
    folder = private/key
    require(folder.resolve(strict=True)==folder and lift.read(folder/'measured.json')==primary and
            sha((folder/'applied.bin').read_bytes())==primary['commands'], 'source changed')
    token = replay_token(start,key,primary)
    guard()
    finish = ledger.claim(pin(['replay',key]),key,None,encode(token))
    lift.save(folder/'replay.spent',token)
    guard()
    pid,back = submit(folder,start,trial,H,token)
    require(type(pid) is int and pid>0 and pid!=os.getpid() and back['attested']==token['attested'] and
            back['replayed']==pin(motion(start,key,primary)), 'wrong or unverified replay')
    finish(encode(dict(pid=pid,primary_pid=os.getpid(),replay=back)))
    return dict(primary=primary,replay=back,separate_process=True)


def brain_worker(identity, exchange, *, prepare_model):
    """Adapt a data-only third-party upper process. No transport or authority in this helper.

    The organizer's prepare_model(packet,mode) returns (stable model key, bytes). For
    a native VLM the key MUST match its actual model gateway, not a per-arm nonce.
    exchange is a bounded, authenticated call. A 16-byte challenge is stripped by the
    remote wrapper before the model sees its input. The echoed receipt is not a model ID.
    Reply = sha256(challenge + payload), tag, decision, u64le compute ns, [8x7 f32le].
    tag 0: delegate flag and direct fallback; tag 1: DONE flag and no actions. A null
    model clock is encoded as zero; actual waiting is always metered by the evaluator.
    """
    from hashlib import sha256
    from secrets import token_bytes
    import numpy as np
    from vla_diag_rua_matched import valid
    require(valid(identity), 'unbound upper identity')
    pending = []
    def prepare(packet,mode):
        require(not pending and mode in ('brain','done'), 'stale upper transaction')
        key,data = prepare_model(packet,mode)
        require(valid(key) and type(data) is bytes and 0<len(data)<=4*1024*1024, 'bad model input')
        pending.append((mode,sha(data)))
        return key,data
    def ask(data,cut):
        require(len(pending)==1 and len(pending[0])==2 and pending[0][1]==sha(data), 'unbound request')
        mode,_ = pending.pop()
        challenge = token_bytes(16)
        request = challenge+data
        pending.append((mode,sha256(request).digest(),challenge))
        raw = exchange(request,cut)
        require(type(raw) is bytes and len(raw)==42+(28*H if mode=='brain' else 0), 'partial upper answer')
        return challenge+raw
    def decode(response):
        require(len(pending)==1 and len(pending[0])==3, 'unissued answer')
        mode,expected,challenge = pending.pop()
        raw = response[16:]
        require(response[:16]==challenge and raw[:32]==expected and raw[32]==int(mode=='done') and
                raw[33] in (0,1), 'stale or wrong task answer')
        block = None if mode=='done' else np.frombuffer(raw[42:],'<f4').reshape(H,7)
        return bool(raw[33]),block,int.from_bytes(raw[34:42],'little') or None
    return Worker(identity,prepare,ask,decode)
