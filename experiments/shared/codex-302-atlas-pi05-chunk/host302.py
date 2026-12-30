"""One simulator role. Use a private authorized duplex pipe; stdout carries only policy inputs."""
import argparse
import gc
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

# Save two protocol descriptors before any extension can log. No subprocess inherits them.
if __name__=='__main__' and len(sys.argv)>1 and sys.argv[1]=='live':
    transport = SimpleNamespace(stdin=os.fdopen(os.dup(1),'wb'), stdout=os.fdopen(os.dup(0),'rb'))
    os.dup2(2,1)
    with open(os.devnull,'rb') as null:
        os.dup2(null.fileno(),0)

sys.path.insert(0,str(Path(__file__).resolve().parent))
import paired302 as link
from paired302 import o, pin, need, load, digest, N, H, SCRIPTS
import camera257 as camera
from reset257 import write
import gate302 as calibration
import native_reset as reset
import vla_diag as client
import vla_diag_atlas_session as sim
import vla_diag_atlas_breadth as breadth
import vla_diag_atlas_components as components
from vla_diag_atlas_low_session import LowTrial
from vla_diag_atlas_metrics import clock_report
from auditable_verifier import make_deterministic_env
import numpy as np


def read(path):
    need(path.resolve(strict=True)==path,'indirect input')
    return load(path.read_bytes())


def trial_for(record, ticket, identity):
    t = record['task']
    cls = LowTrial if record['layer']=='low' else sim.Trial
    trial = cls(t['scene_id'],t['init'],t['goal'])
    need(trial.prompt==t['instruction'] and trial.key(**identity,budget=N)==ticket['key'] and
         t['request_id']==ticket['request'] and t['goal']==('ap-br','ar-bp')[ticket['slot']%2], 'trial mismatch')
    return trial


def handover(kit, record, trial, slot, egl):
    path = kit/f'{slot:04d}'/'episode.bddl'
    task = record['task']
    seed = task['seed']
    reset.seed(seed)
    env = make_deterministic_env(str(path),use_camera=egl is not None,gpu_id=0 if egl is None else egl)
    try:
        state = reset.observe(env,trial.scene,seed)
        actual = dict(bddl=digest(path.read_bytes()),seed=seed,trace=state['trace'],end=state['end'])
        need(reset.passed(state) and env.env.parsed_problem['goal_state']==task['predicates'] and
             all(record['expected'][k]==v for k,v in actual.items()), 'changed physical start')
        if egl is not None:
            need(env.sim.model._model.vis.quality.offsamples==0,'unexpected camera sampling')
            actual['rgb'] = {v:camera.view_hash(env.sim.render(width=256,height=256,camera_name=v))
                             for v in o.gate.CAMERAS}
            need(o.gate.admit(record,actual)==trial.prompt,'wrong goal')
        return env,actual
    except BaseException:
        env.close()
        raise


def warm(peer):
    expected = link.file('gate.json')['records'][:3]
    need(peer.info['interface']==calibration.p.INTERFACE and peer.info['file_sha256']==calibration.ADAPTER,
         'wrong worker')
    anchors = []
    for key,row in zip(link.CALIBRATION,expected,strict=True):
        if key!='next':
            peer.reset()
        block,ms = peer.predict(calibration.frame(key))
        need(ms>0 and digest(block.astype('<f4').tobytes())==row['commands'],'worker failed calibration')
        anchors.append(row['commands'])
    return anchors


class Measured:
    def __init__(self,peer,record,first):
        self.peer, self.spec, self.queue = peer,peer.spec,peer.queue
        self.first, self.record = first,record
        self.packets, self.blocks = [],[]
        self.started = False

    def reset(self):
        need(not self.started,'already started')
        self.peer.reset()
        need(not self.queue,'stale actions')
        self.started = True

    def predict(self,obs):
        need(self.started and not self.queue and len(self.packets)<N//H and
             set(obs)==set(o.FIELDS)|{'instruction'} and obs['instruction']==self.record['task']['instruction'],
             'wrong query, state channel or unspent block')
        packet = digest(client.encode(obs,self.spec))
        if not self.packets:
            need(packet==self.first['packet'] and self.first['rgb']==self.record['expected']['rgb'] and
                 o.make_packet(obs,obs['instruction'])==self.first,'unqualified first input')
        self.packets.append(packet)
        block,ms = self.peer.predict(obs)
        need(block.shape==(H,7) and block.dtype==np.float32 and np.isfinite(block).all() and np.abs(block).max()<=1
             and np.isfinite(ms) and ms>0,'changed commands')
        self.blocks.append(block.copy())
        return block,ms

    def confirm(self,tape):
        need(not self.queue and len(self.blocks)==len(self.packets)==N//H and tape.shape==(N,7) and
             tape.dtype==np.dtype('<f4') and np.vstack(self.blocks).tobytes()==tape.tobytes(),'delivery mismatch')
        return dict(actions=digest(tape.tobytes()),packets=self.packets,wire_views=self.first['rgb'])


def replay(a, roster, plan):
    need(os.environ['CUDA_VISIBLE_DEVICES']=='' and not any(k.startswith('ATLAS_') for k in os.environ)
         and 'MUJOCO_EGL_DEVICE_ID' not in os.environ and read(a.root/'assignment.json')==plan,
         'not isolated replay')
    ticket, = [t for t in plan['tickets'] if t['slot']==a.slot]
    path = a.root/ticket['key']
    need(read(path/'attempt.json')==ticket,'wrong attempt')
    write(path/'replay.lock',ticket)
    record = roster[ticket['request']]
    trial = trial_for(record,ticket,plan['identity'])
    tape = np.load(path/'actions.npy',allow_pickle=False)
    env,_ = handover(a.kit,record,trial,a.slot,None)
    try:
        cmds,physics,detail,online = sim.episode(env,trial,N,replay=tape)
    finally:
        env.close()
    primary = read(path/'primary.json')
    times = clock_report(primary['private'].pop('clock'),N,physics['process']['terminal']['strict_first'])
    need(online is None and len(detail['states'])==N and tape.tobytes()==cmds.tobytes() and
         pin(physics)==pin(primary['physical']) and pin(primary['private'])==pin(detail) and
         pin(times)==pin(primary['online']['clock']), 'CPU replay, motion or clock mismatch')
    write(path/'replay.json',dict(key=ticket['key'],digest=pin(physics)))


def issue(a,record,ticket,identity,peer,egl):
    trial = trial_for(record,ticket,identity)
    path = a.root/ticket['key']
    path.mkdir()
    write(path/'attempt.json',ticket)
    i = ticket['slot']
    env,actual = handover(a.kit,record,trial,i,egl)
    try:
        measured = Measured(peer,record,link.file('optical.json')[i]['first'])
        tape,physics,detail,online = sim.episode(env,trial,N,client=measured)
        proof = measured.confirm(tape)
    finally:
        env.close()
    with (path/'actions.npy').open('xb') as f:
        np.save(f,tape,allow_pickle=False)
    write(path/'primary.json',dict(physical=physics,private=detail,online=online))
    clean = {k:v for k,v in os.environ.items() if not k.startswith('ATLAS_') and
             k not in ('MUJOCO_EGL_DEVICE_ID','MUJOCO_GL','PYOPENGL_PLATFORM')}
    clean['CUDA_VISIBLE_DEVICES'] = ''
    subprocess.run([sys.executable,'-B','-S',str(Path(__file__).resolve()),'replay',
                    '--phase',a.phase,'--kit',str(a.kit),'--root',str(a.root),'--plan',a.plan,'--slot',str(i)],
                   env=clean,stdin=subprocess.DEVNULL,check=True,timeout=240)
    need(read(path/'replay.json')==dict(key=ticket['key'],digest=pin(physics)),'bad CPU proof')
    ms = online.pop('worker_ms')
    need(len(ms)==N//H and min(ms)>0 and np.isfinite(ms).all(),'missing timing')
    online['worker_ms_p50_p95'] = np.percentile(ms,[50,95]).tolist()
    row = dict(key=ticket['key'],goal=trial.goal,condition='clean',physical=physics,online=online,
               replay=pin(physics),effect=None)
    result = dict(ticket=ticket,actual=actual,transport=proof,result=row)
    flags = breadth.checked_trial(trial,row,N,identity)
    components.validate_events(trial,N,row,H,flags)
    link.audit.check(record,result,ticket,H)
    write(path/'receipt.json',result)
    return result


def run(a,roster,plan):
    need(a.root.resolve()==a.root and not a.root.exists() and not a.root.is_symlink() and
         os.environ['CUDA_VISIBLE_DEVICES']=='' and not {'torch','jax','libero','mujoco','robosuite'} & set(sys.modules)
         and read(a.release)==plan,'fresh host and independent permit required')
    a.root.mkdir(mode=0o700)
    write(a.root/'assignment.json',plan)
    need(reset.configure(a.root)==camera.cpu.STACK,'changed physics stack')
    receipts = []
    with camera.exclusive_device(a.gpu) as egl:
        need(os.environ['ATLAS_POLICY_DEVICE']==a.device,'wrong GPU')
        peer = client.Client(transport,SCRIPTS/'vla_diag_pi05_chunk.py')
        write(a.root/'warm.json',warm(peer))
        for t in plan['tickets']:
            camera.visible(a.gpu,set())
            receipts.append(issue(a,roster[t['request']],t,plan['identity'],peer,egl))
            gc.collect()
            camera.visible(a.gpu,set())
            print('verified',t['slot'],flush=True)
    write(a.root/'receipts.json',receipts)
    print('sealed',pin(receipts),flush=True)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest='mode',required=True)
    for mode in ('inspect','replay','live'):
        cmd = commands.add_parser(mode)
        cmd.add_argument('--kit',type=Path,required=True)
        cmd.add_argument('--phase',choices=('pair','rest'),required=True)
        if mode!='inspect':
            cmd.add_argument('--plan',required=True)
            cmd.add_argument('--root',type=Path,required=True)
        if mode=='replay':
            cmd.add_argument('--slot',type=int,required=True)
        if mode=='live':
            cmd.add_argument('--release',type=Path,required=True)
            cmd.add_argument('--gpu',type=int,required=True)
            cmd.add_argument('--device',required=True)
    a = cli.parse_args()
    roster = camera.locked(a.kit)
    plan = link.prepare(roster,a.phase)
    for t in plan['tickets']:
        trial_for(roster[t['request']],t,plan['identity'])
    if a.mode=='inspect':
        print(pin(plan))
    else:
        need(pin(plan)==a.plan and a.root.is_absolute() and a.kit.is_absolute(),'wrong plan or paths')
        (replay if a.mode=='replay' else run)(a,roster,plan)
