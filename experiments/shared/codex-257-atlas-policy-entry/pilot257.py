"""First reference-class pair. A separate signed release and worker profile are mandatory."""
from __future__ import annotations
import argparse
import gc
import math
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import worker257 as worker
from worker257 import cam, need, load, write, encode, digest, pin
from camera257 import cpu, gate, np, HERE
import vla_diag_atlas_session as sim
import vla_diag_atlas_breadth as breadth
import vla_diag_atlas_components as components
from vla_diag_atlas_low_session import LowTrial
from vla_diag_atlas_metrics import clock_report
from vla_diag import encode as wire
from auditable_verifier import make_deterministic_env
import native_reset as reset

IDENTITY = dict(policy=cam.INTERFACE['revision'],adapter=cam.ADAPTER_HASH,reset_seed=60500)
N, H = 560, 10
SLOTS = (0,1)
SUFFIX = tuple(range(2,12))


def read(path):
    need(not path.is_symlink() and path.is_file(), 'missing receipt')
    return load(path.read_bytes())


def job(panel,i,*,only_suffix=False):
    need(type(only_suffix) is bool and type(i) is int and i in (SUFFIX if only_suffix else SLOTS),
         'request outside this release')
    record = list(panel.values())[i]
    t = record['task']
    cls = LowTrial if record['layer']=='low' else sim.Trial
    trial = cls(t['scene_id'],t['init'],t['goal'])
    key = trial.key(**IDENTITY,budget=N)
    frozen = read(HERE/'entry.json')
    need(pin(frozen)==cpu.ENTRY and frozen['smol']['jobs'][i]==dict(request=t['request_id'],key=key)
         and trial.prompt==t['instruction'] and t['goal']==('ap-br','ar-bp')[i%2], 'not the frozen pair')
    return record,trial,dict(slot=i,request=t['request_id'],key=key,kit=cpu.KIT)


def assignment(panel, profile):
    check = worker.validate(profile)
    tickets = [job(panel,i)[2] for i in SLOTS]
    a,b = [job(panel,i)[0] for i in SLOTS]
    need(a['task']['start_id']==b['task']['start_id'] and a['expected']['bddl']!=b['expected']['bddl']
         and all(a['expected'][k]==b['expected'][k] for k in ('trace','end','seed','rgb')), 'not opposite tasks')
    return dict(kind='reference-first-pair-v1',entry=cpu.ENTRY,worker=check,identity=IDENTITY,
                device=worker.HW,budget=N,frequency=20,horizon=H,tickets=tickets)


class Transport:
    """Audit actual observation and action bytes, without another render or another policy call."""
    def __init__(self, client, record):
        self.client, self.spec, self.queue = client, client.spec, client.queue
        self.record, self.inputs, self.blocks, self.wire_views = record, [], [], None
        self.started = False

    def reset(self):
        need(not self.started,'second initialization')
        self.client.reset()
        need(not self.queue, 'queue survived reset')
        self.started = True

    def predict(self, obs):
        need(self.started and not self.queue and len(self.blocks)<N//H and
             set(obs)==set(sim.channels(self.spec))|{'instruction'} and
             obs['instruction']==self.record['task']['instruction'], 'extra call or unexpected policy fields')
        if not self.blocks:
            self.wire_views = {name:cam.view_hash(obs[name+'_image']) for name in gate.CAMERAS}
            need(self.wire_views==self.record['expected']['rgb'], 'first request did not use the admitted views')
        self.inputs.append(digest(wire(obs,self.spec)))
        a,ms = self.client.predict(obs)
        need(a.dtype==np.float32 and a.shape==(H,7) and np.isfinite(a).all() and np.abs(a).max()<=1,
             'invalid chunk')
        self.blocks.append(a.copy())
        return a,ms

    def verify(self,tape):
        need(not self.queue and len(self.inputs)==len(self.blocks)==N//H and tape.dtype==np.float32 and
             tape.shape==(N,7) and np.vstack(self.blocks).tobytes()==tape.tobytes(), 'wrong execution trace')
        return dict(wire_views=self.wire_views, packets=self.inputs, actions=digest(tape.tobytes()))


def handover(folder,panel,i,egl,*,only_suffix=False):
    record,trial,_ = job(panel,i,only_suffix=only_suffix)
    t = record['task']
    path = folder/f'{i:04d}'/'episode.bddl'
    seed = t['seed']
    reset.seed(seed)
    env = make_deterministic_env(str(path),use_camera=egl is not None,gpu_id=0 if egl is None else egl)
    try:
        state = reset.observe(env,trial.scene,seed)
        actual = dict(bddl=digest(path.read_bytes()),seed=seed,trace=state['trace'],end=state['end'])
        need(reset.passed(state) and env.env.parsed_problem['goal_state']==t['predicates'] and
             all(record['expected'][k]==v for k,v in actual.items()), 'different physical start')
        if egl is not None:
            need(env.sim.model._model.vis.quality.offsamples==0, 'unexpected sampling')
            actual['rgb'] = {v:cam.view_hash(env.sim.render(width=256,height=256,camera_name=v)) for v in gate.CAMERAS}
            need(gate.admit(record,actual)==trial.prompt,'prompt')
        return env,actual
    except BaseException:
        env.close()
        raise


def check(panel,i,receipt,*,only_suffix=False):
    record,trial,ticket = job(panel,i,only_suffix=only_suffix)
    need(set(receipt)=={'ticket','actual','transport','result'} and
         encode(receipt['ticket'])==encode(ticket) and gate.admit(record,receipt['actual'])==trial.prompt,'ticket')
    report = receipt['transport']
    row = receipt['result']
    need(set(report)=={'wire_views','packets','actions'} and report['wire_views']==receipt['actual']['rgb']
         and report['actions']==row['physical']['commands_sha256'] and type(report['packets']) is list
         and len(report['packets'])==N//H and all(breadth.valid_hash(k) for k in report['packets']), 'transport')
    online = row['online']
    need(set(online)=={'clock','query_ticks','changed_queries','changed_frames','worker_ms_p50_p95'},'timing')
    a,b = online['worker_ms_p50_p95']
    need(type(a) is type(b) is float and 0<a<=b and math.isfinite(b), 'worker timing')
    flags = breadth.checked_trial(trial,row,N,IDENTITY)
    return components.validate_events(trial,N,row,H,flags)


def playback(folder,root,panel,i,*,only_suffix=False):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and 'MUJOCO_EGL_DEVICE_ID' not in os.environ and
         not any(k.startswith('ATLAS_') for k in os.environ),'not CPU-only')
    _,trial,ticket = job(panel,i,only_suffix=only_suffix)
    path = root/ticket['key']
    need(encode(read(path/'attempt.json'))==encode(ticket), 'wrong replay')
    write(path/'replay.lock',ticket)
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env,_ = handover(folder,panel,i,None,only_suffix=only_suffix)
    try:
        cmds,physics,detail,online = sim.episode(env,trial,N,replay=tape)
    finally:
        env.close()
    source = read(path/'primary.json')
    stamps = source['private'].pop('clock')
    times = clock_report(stamps,N,physics['process']['terminal']['strict_first'])
    need(online is None and len(detail['states'])==N and tape.tobytes()==cmds.tobytes()
         and encode(physics)==encode(source['physical']) and encode(source['private'])==encode(detail)
         and encode(times)==encode(source['online']['clock']), 'replay or clock disagreement')
    write(path/'replay.json',dict(key=ticket['key'],digest=pin(physics)))


def issue(a,panel,i,egl,client,*,only_suffix=False):
    record,trial,ticket = job(panel,i,only_suffix=only_suffix)
    path = a.out/ticket['key']
    path.mkdir()
    write(path/'attempt.json',ticket)
    env,actual = handover(a.kit,panel,i,egl,only_suffix=only_suffix)
    try:
        wrapper = Transport(client,record)
        tape,physics,detail,online = sim.episode(env,trial,N,client=wrapper)
        transport = wrapper.verify(tape)
    finally:
        env.close()
        del env
        gc.collect()
    with (path/'actions.npy').open('xb') as f:
        np.save(f,tape,allow_pickle=False)
    write(path/'primary.json',dict(physical=physics,private=detail,online=online))
    env = {k:v for k,v in os.environ.items() if not k.startswith('ATLAS_') and
           k not in ('MUJOCO_EGL_DEVICE_ID','MUJOCO_GL','PYOPENGL_PLATFORM')}
    env['CUDA_VISIBLE_DEVICES'] = ''
    reader = HERE/'suffix257.py' if only_suffix else Path(__file__).resolve()
    subprocess.run([sys.executable,'-B','-S',str(reader),str(a.kit),'--replay',str(a.out),
                    '--slot',str(i),'--release',a.release],check=True,env=env,timeout=260)
    need(read(path/'replay.json')==dict(key=ticket['key'],digest=pin(physics)), 'bad CPU proof')
    ms = online.pop('worker_ms')
    need(len(ms)==N//H and min(ms)>0 and np.isfinite(ms).all(),'query duration')
    online['worker_ms_p50_p95'] = np.percentile(ms,[50,95]).tolist()
    row = dict(key=ticket['key'],goal=trial.goal,condition='clean',physical=physics,online=online,
               replay=pin(physics),effect=None)
    result = dict(ticket=ticket,actual=actual,transport=transport,result=row)
    check(panel,i,result,only_suffix=only_suffix)
    write(path/'receipt.json',result)
    return result


def paired(panel,receipts):
    need(type(receipts) is list and len(receipts)==2,'missing assignment')
    for i,row in enumerate(receipts):
        check(panel,i,row)
    return dict(ledger=pin(receipts), requests=2, starts=1, replayed_ticks=2*N,
                policy_calls=2*(N//H), score=None)


def run(a,panel,expected):
    return measured(a,panel,expected,only_suffix=False,verify=paired)


def measured(a,panel,expected,*,only_suffix,verify):
    grant = HERE/('suffix-release.json' if only_suffix else 'pair-release.json')
    worker.release(grant,expected,a.release,a.out)
    slots = SUFFIX if only_suffix else SLOTS
    need(encode(expected['tickets'])==encode([job(panel,i,only_suffix=only_suffix)[2] for i in slots]),
         'deployment and requested slots differ')
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and os.environ['HF_HUB_OFFLINE']=='1' and
         os.environ['TRANSFORMERS_OFFLINE']=='1','host precondition')
    worker.check_launcher(a.worker_python)
    a.out.mkdir(mode=0o700,exist_ok=False)
    write(a.out/'assignment.json',expected)
    need(reset.configure(a.out)==cpu.STACK,'different runtime')
    rows = []
    with cam.exclusive_device(a.gpu) as egl:
        worker.device(a.gpu,a.device)
        with sim.policy_worker(cam.ADAPTER,a.worker_python,a.dependencies) as client:
            profile = worker.warm(client,a.gpu)
            need(cam.check_profile(profile)==expected['worker']['profile'],'policy profile changed')
            write(a.out/'profile.json',profile)
            for i in slots:
                cam.visible(a.gpu,{client.proc.pid})
                rows.append(issue(a,panel,i,egl,client,only_suffix=only_suffix))
                cam.visible(a.gpu,{client.proc.pid})
        worker.device(a.gpu,a.device)
    report = verify(panel,rows)
    write(a.out/'receipts.json',rows)
    write(a.out/'complete.json',report)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kit',type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--out',type=Path)
    mode.add_argument('--replay',type=Path)
    mode.add_argument('--validate-only',action='store_true')
    p.add_argument('--gpu',type=int)
    p.add_argument('--slot',type=int)
    for name in ('device','dependencies','worker-python','release'):
        p.add_argument('--'+name)
    a = p.parse_args()
    a.kit = a.kit.resolve(strict=True)
    panel = cam.locked(a.kit)
    if a.validate_only:
        result = dict(keys=[job(panel,i)[2]['key'] for i in SLOTS],score=None)
    elif a.check:
        result = paired(panel,read(a.check))
    else:
        assignment_doc = assignment(panel,read(HERE/'worker-b.json'))
        need(pin(assignment_doc)==a.release,'wrong release')
        if a.replay:
            need(encode(read(a.replay/'assignment.json'))==encode(assignment_doc) and
                 encode(read(HERE/'pair-release.json'))==encode(assignment_doc),'unbound replay')
            playback(a.kit,a.replay,panel,a.slot)
            sys.exit(0)
        need(all((a.gpu is not None,a.device,a.worker_python,a.dependencies)), 'incomplete args')
        result = run(a,panel,assignment_doc)
    print(encode(result).decode())
