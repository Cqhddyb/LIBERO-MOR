"""Atlas lockstep evaluation. Keep the simulator and trusted policy in separate processes."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from pathlib import Path
import hashlib
import os
import subprocess
import sys
import tempfile

import numpy as np

import vla_diag_atlas as bank
import vla_diag_atlas_faults as faults
from vla_diag_atlas_language import ATOMS, requests
from vla_diag_atlas_metrics import TransferRecorder, need, clock_report
from auditable_verifier import check_sim_healthy

PROTOCOL = 'atlas-transfer-lockstep-v1'
HERE = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Trial:
    scene_id: str
    init: int
    goal: str
    condition: str = 'clean'

    @property
    def scene(self):
        return bank.SCENES[self.scene_id]

    @property
    def recorder_scene_id(self):
        # Vocabulary for the contact recorder only. Never used for the reset or trial key.
        return self.scene_id

    @property
    def language(self):
        if self.condition in ('clean',*faults.CHANNEL,*faults.PHYSICS):
            return None
        options = [x for x in requests(self.scene,self.init) if x.key == self.condition]
        need(len(options)==1 and options[0].allowed[0] == self.goal, 'prompt not bound to the canonical anchor')
        return options[0]

    @property
    def prompt(self):
        return self.language.wording if self.language else self.scene.detail(self.goal)['instruction']

    def key(self, *, policy, adapter, budget, reset_seed):
        # No path, hostname, sharding, time, or experiment nickname in the request identity.
        dual = self.goal in ('ap-br','ar-bp')
        need((self.goal in ATOMS or (dual and self.condition=='clean')) and type(budget) is int and budget>=20,
             'unknown goal, unsupported dual intervention or missing evaluation window')
        protocol = 'atlas-dual-lockstep-v1' if dual else PROTOCOL
        meta = self.scene.compile(self.init,self.goal)[0]
        return bank.sha(bank.canonical(dict(protocol=protocol, bddl=meta['bddl_sha256'],
            start=meta['start_id'], seed=meta['seed'], condition=self.condition, prompt=self.prompt,
            policy=policy, adapter=adapter, budget=budget, reset_seed=reset_seed, control_hz=20)))


def channels(spec):
    keys = list(spec['rgb_views'])
    need(keys in ([faults.CAM],[faults.CAM,faults.WRIST]),'unexpected camera')
    if spec['uses_proprio']:
        keys.extend((faults.POS,faults.QUAT,faults.FINGERS))
    return keys


def applicable(trial,spec):
    if trial.language is not None and not spec['uses_language']:
        return False
    return trial.condition not in faults.CHANNEL or faults.CHANNEL[trial.condition] in channels(spec)


@contextmanager
def policy_worker(adapter, python, dependencies):
    # Reuse the existing wire contract. Do not call Core selection or load any old manifests.
    from vla_diag import Client
    device = os.environ['ATLAS_POLICY_DEVICE']
    need(device.startswith('GPU-'), 'expected verified device')
    env = dict(os.environ,CUDA_VISIBLE_DEVICES=device,PYTHONPATH=str(dependencies),
               PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    for key in ('LIBERO_CONFIG_PATH','MUJOCO_EGL_DEVICE_ID','ATLAS_POLICY_DEVICE','PWD','OLDPWD'):
        env.pop(key,None)
    path = Path(adapter).resolve(strict=True)
    with tempfile.TemporaryDirectory() as cwd, subprocess.Popen(
            [str(python),str(HERE/'vla_diag_worker.py'),str(path)],cwd=cwd,env=env,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            yield Client(proc,path)
            proc.stdin.close()
            need(proc.wait(timeout=60)==0,'model process did not exit cleanly')
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def atom_codes(env,rec,scene):
    body = rec.monitor.body_to_instance
    pairs = {frozenset(body.get(int(rec.m.geom_bodyid[g])) for g in pair)
             for pair in rec.d.contact.geom[:rec.d.ncon]}
    codes = []
    for atom in ATOMS:
        p = scene.detail(atom)['predicates'][0]
        direct = frozenset((p[1],p[2].removesuffix('_contain_region'))) in pairs
        codes.append(int(bool(env.env._eval_predicate(p))) + 2*int(direct))
    return codes


def terminal_readout(window, lang):
    need(len(window)==10 and all(len(r)==4 and all(type(x) is int and 0<=x<=3 for x in r) for r in window),
         'expected ten four-way placement observations')
    native = {k:all(row[j]&1 for row in window) for j,k in enumerate(ATOMS)}
    direct = {k:all(row[j]==3 for row in window) for j,k in enumerate(ATOMS)}
    return dict(window=[''.join(map(str,col)) for col in zip(*window,strict=True)],
                predicates=native,supported=direct,language=lang.score(direct) if lang else None)


def observation_change(key, clean, sent):
    # Match the worker cast, not the simulator's float64 state precision.
    dtype = np.uint8 if key in (faults.CAM,faults.WRIST) else np.float32
    return not np.array_equal(np.asarray(clean[key],dtype=dtype),np.asarray(sent[key],dtype=dtype))


def episode(env, trial, horizon, *, client=None, replay=None, physics_start=11, strength=1, capture_until=20):
    """Run from an already checked handover. Replay takes exactly the commands used in the policy branch."""
    need((client is None)!=(replay is None), 'choose policy or replay')
    if replay is not None:
        need(replay.shape==(horizon,7) and replay.dtype==np.float32 and np.isfinite(replay).all()
             and np.max(abs(replay))<=1,'invalid replay')
    e, scene, mode, lang = env.env, trial.scene, trial.condition, trial.language
    need(trial.goal in ATOMS or mode=='clean', 'dual trials are clean only')
    target = bank.inst(scene.assignments(trial.goal)[0][0])
    bid = e.obj_body_id[target]
    j2 = int(e.robots[0]._ref_joint_pos_indexes[1])
    sensor = None
    if client is not None:
        need(applicable(trial,client.spec), 'NC')
        keys = channels(client.spec)
        prompt = trial.prompt
        if mode in faults.CHANNEL:
            sensor = faults.SensorFault(mode,keys)
        client.reset()
        raw = e._get_observations()
    need(type(capture_until) is int and 20<=capture_until<=horizon and
         type(physics_start) is int and 1<physics_start<=capture_until-5 and
         type(strength) is int and strength in (0,1), 'invalid effect measurement window')
    need((strength==1 and physics_start==11) or mode in ('shoulder','lateral_push'), 'not an actuation fault')
    phys = (faults.PhysicsFault(e,mode,target,start=physics_start,strength=strength)
            if mode in faults.PHYSICS else None)
    states,commands,calls,changed,ms,positions,joints,window = [],[],[],[],[],[],[],[]
    dual = trial.goal not in ATOMS
    trace = []
    owners = [bank.inst(scene.assignments(g)[0][0]) for g in ATOMS] if dual else []
    rec = TransferRecorder(env,trial.recorder_scene_id,trial.goal,horizon)
    z0 = float(rec.d.xpos[bid,2])
    for t in range(1,horizon+1):
        if replay is not None:
            action = replay[t-1].copy()
        else:
            view = sensor.advance(t,raw) if sensor else {k:raw[k] for k in keys}
            if not client.queue:
                if sensor and observation_change(sensor.key,raw,view):
                    changed.append(t)
                if client.spec['uses_language']:
                    view['instruction'] = prompt
                chunk,elapsed = rec.clock.synchronous(client.predict,view)
                client.queue.extend(chunk)
                calls.append(t)
                ms.append(float(elapsed))
            action = client.queue.popleft().copy()
        commands.append(action.copy())
        with phys.tick(t) if phys else nullcontext():
            raw,_,_,_ = e.step(action)
        check_sim_healthy(env)
        state = np.asarray(env.get_sim_state(),dtype='<f8').tobytes()
        states.append(hashlib.sha256(state).hexdigest())
        if t<=capture_until:
            positions.append(rec.d.xpos[bid].copy().tolist())
            joints.append(float(rec.d.qpos[j2]))
        if dual or t>horizon-10:
            codes = atom_codes(env,rec,scene)
            if t>horizon-10:
                window.append(codes)
        rec.tick(commands[-1][-1])
        if dual:
            # Flag target finger contact independently of any contact on the second target.
            trace.append([code + 4*int(obj in rec.fingers[-1]) for code,obj in zip(codes,owners,strict=True)])
    c = np.stack(commands).astype('<f4')
    result = rec.finish()
    times = result.pop('clock')
    endpoint = terminal_readout(window,lang)
    expected = all(endpoint['predicates'][atom] for atom in trial.goal.split('-'))
    need(result['terminal']['goal_maintained']==expected, 'predicate disagreement')
    before = dict(touched=any(target in tick for tick in rec.robot_touch[:10]),
                  grasped=any(t<=10 for t in result['stable_grips'][target]),
                  lifted_30mm=bool(max(p[2]-z0 for p in positions[:10])>=.03))
    if trial.goal not in ATOMS:
        before = None  # pretrigger features describe only a single, perturbed target
    if lang is not None and lang.ambiguous:
        # The anchor only selects an equivalent BDDL prefix, not a preferred goal or target.
        result = None
        before = None
        times['first_strict'] = None
    physical = dict(process=result,endpoint=endpoint,pretrigger=before,
                    commands_sha256=hashlib.sha256(c.tobytes()).hexdigest(),
                    states_sha256=bank.sha(bank.canonical(states)),end=states[-1],
                    actuation=phys.stats() if phys else None)
    if dual:
        physical['dual'] = dict(atoms={k:''.join(map(str,col)) for k,col in zip(ATOMS,zip(*trace,strict=True),strict=True)},
                                prefix12=hashlib.sha256(c[:12].tobytes()).hexdigest())
    private = dict(states=states,j2_rad=joints,xyz=positions)
    if physics_start!=11:
        private['target_touched_before_trigger'] = any(target in tick for tick in rec.robot_touch[:physics_start-1])
    online = None
    if client is not None:
        online = dict(clock=times,query_ticks=calls,changed_queries=changed,
                      changed_frames=sensor.modified if sensor else [],worker_ms=ms)
        private['clock'] = rec.clock.fields()
        need(clock_report(private['clock'],horizon,result['terminal']['strict_first'] if result else None)==times,
             'clock reconstruction')
    return c,physical,private,online


def paired_effect(mode,ref,probe,ref_actions,actions):
    need(ref['states'][:10]==probe['states'][:10] and np.array_equal(ref_actions[:10],actions[:10]),'pretrigger mismatch')
    if mode=='zero':
        need(ref['states']==probe['states'] and np.array_equal(ref_actions,actions),'zero path changed')
        return dict(identity=True)
    if mode in ('shoulder','lateral_push'):
        need(np.array_equal(ref_actions[:20],actions[:20]),'changed action in effect window')
        if mode=='shoulder':
            v = float(np.max(abs(np.asarray(ref['j2_rad'])[10:20]-np.asarray(probe['j2_rad'])[10:20])))
            return dict(max_j2_rad=v,effective=v>=.001)
        v = float(1000*np.linalg.norm(np.asarray(ref['xyz'])[10:20]-np.asarray(probe['xyz'])[10:20],axis=1).max())
        return dict(max_displacement_mm=v,effective=v>=10)
    need(mode in faults.CHANNEL,'not a matched fault')
    return dict(first_action_change=next((i for i,(a,b) in enumerate(zip(ref_actions,actions,strict=True),1)
                                         if not np.array_equal(a,b)),None))
