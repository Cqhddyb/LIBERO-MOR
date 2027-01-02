"""CPU-only Core first-start check for a direct, tool or hybrid evaluation host.

Capture on each host before loading a policy. Treat the captures as private:
they contain simulator state. Only the comparison is meant to be shared.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import random
import re
import struct
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT/'libero/libero'
SHARED = ROOT/'experiments/shared'
CORE = SHARED/'vla-diag-four-suite-core-probes'
KIT = SHARED/'codex-507-core-settling-trace'
TASK = 'pick_up_the_black_bowl_between_the_plate_and_the_ramekin_and_place_it_on_the_plate'
KEY = 'spatial_00_between_plate_ramekin__init0__s0'
SEED = 61000
STAGES = ['restored', *[f'tick_{i}' for i in range(1,11)], 'handover']
PROTOCOL = dict(schema='core-start-check-v1', episode=KEY, seed=SEED, hz=20, settle=10, camera=False,
                manifest='dfc176704701903435cc9c47ed66ec99d04c0229c9110f900c468bea7d382c84',
                scene='bbdca4ca6e1e5f1f76e5344058726b17ffd108599f61396019de1924090d3462',
                bddl='9b59eb1287802868ad9bc78d58e6d36d4ba31134e679cfdbdf4b0feb660c959b',
                source='4e3eaf7a315bc3bafb6db4837c8eef0e5f8aea717782a2a3ea33139392d966ed',
                verifier='bf74ef7dafe32dc881df4cafc397df5d81f44d941c64d2a8df08b971af0c10bc')
# Two public values, not names for the two native groups. No public value for group B.
ANCHORS = dict(tool='134055c03befe0bfe97af5d4d7d47a31fd84370464e6b8d7eb16aa8e31f01ecc',
               feasibility='993cf0f59e425fa78c9461ea09a71f5dd81b85ce49a69a4beb3ed3dd8052a1d3')
PACKAGES = ('numpy','scipy','mujoco','robosuite','numba','llvmlite','bddl')


def need(ok, why):
    if not ok:
        raise ValueError(why)


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')


def pin(obj):
    return sha256(canonical(obj)).hexdigest()


def unique(pairs):
    data = dict(pairs)
    need(len(data)==len(pairs),'duplicate field')
    return data


def read(path):
    need(path.is_file() and path.stat().st_size < 2**22, 'missing or oversized file')
    return json.loads(path.read_bytes(),object_pairs_hook=unique)


def hashed(path, key):
    data = path.read_bytes()
    if path.suffix in ('.py','.xml','.bddl'):
        data = data.replace(b'\r\n',b'\n')
    need(sha256(data).hexdigest()==key, 'source mismatch: '+path.name)
    return data


def bits(seq):
    return struct.pack(f'<{len(seq)}d',*seq)


def state(row):
    return [row['time'],*row['qpos'],*row['qvel']]


def inputs():
    manifest = read(CORE/'manifest_vla_diag_core_v1.json')
    need(manifest.pop('manifest_sha256') == pin(manifest) == PROTOCOL['manifest'], 'manifest changed')
    ep = manifest['episodes'][0]
    need(ep['episode_id']==KEY and ep['seed']==SEED and ep['init_index']==0 and ep['suite']=='libero_spatial'
         and ep['task_name']==TASK and ep['c1_mode'] is None and ep['probe']=='s0'
         and manifest['control_hz']==20 and manifest['settle_steps']==10, 'wrong Gate key')
    bddl = LIB/'bddl_files/libero_spatial'/(TASK+'.bddl')
    hashed(bddl,PROTOCOL['bddl'])
    hashed(CORE/'auditable_verifier.py',PROTOCOL['verifier'])
    hashed(LIB/'envs/env_wrapper.py','dbcc5e66c03d7d60bc8aff77775cd2c9b5290fba998a6866f35ac7d998bd47ad')
    scene = read(KIT/'scene.json')
    need(pin(scene)==PROTOCOL['scene'],'scene inventory changed')
    for name, digest in scene.items():
        hashed(LIB/name,digest)
    decoder = SHARED/'gemini-001'
    hashed(decoder/'audit_confounds.py','3f61d1e21e000d686835f140900cc1a1cd2ec9c12c6d7587b01ff249ed27cadd')
    sys.path.insert(0,str(decoder))
    from audit_confounds import load_pruned_init_stdlib
    blob = hashed(LIB/'init_files/libero_spatial'/(TASK+'.pruned_init'),
                  'cbbc73792ce546c9bec181fd328a411d3183074840b282671dee481511381d0a')
    shape, rows, invalid = load_pruned_init_stdlib(blob)
    need(not invalid and shape==(50,92) and sha256(bits(rows[0])).hexdigest()==PROTOCOL['source'],'wrong input')
    return bddl,rows[0],ep['goal_predicates']


def setup(scratch, jit):
    """Call only in a fresh, dedicated process. Never change a running simulator."""
    need(jit in ('on','off') and not any(m in sys.modules for m in ('numpy','numba','robosuite','mujoco')),
         'capture needs a clean Python process')
    for name in ('MUJOCO_EGL_DEVICE_ID','PYOPENGL_PLATFORM','DISPLAY','WAYLAND_DISPLAY'):
        os.environ.pop(name,None)
    backend = 'glx' if sys.platform.startswith('linux') else 'glfw'
    os.environ.update(CUDA_VISIBLE_DEVICES='',MUJOCO_GL=backend,NUMBA_DISABLE_JIT='0' if jit=='on' else '1',
                      NUMBA_CACHE_DIR=str(scratch/'numba'),MPLCONFIGDIR=str(scratch/'mpl'),
                      LIBERO_CONFIG_PATH=str(scratch),OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',
                      MKL_NUM_THREADS='1',NUMBA_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1')
    with (scratch/'config.yaml').open('x',encoding='utf-8') as f:
        f.write('{}\n')
    sys.path[:0] = [str(ROOT),str(CORE)]
    import numpy as np
    import numba
    import robosuite
    import auditable_verifier as judge
    from robosuite.utils.control_utils import opspace_matrices
    need(os.environ['MUJOCO_GL']==backend and os.environ['CUDA_VISIBLE_DEVICES']=='', 'unexpected renderer')
    need(robosuite.macros.ENABLE_NUMBA and bool(numba.config.DISABLE_JIT)==(jit=='off') and
         hasattr(opspace_matrices,'signatures')==(jit=='on'), 'JIT setting did not take effect')
    versions = {k:version(k) for k in PACKAGES}
    versions['python'] = '.'.join(map(str,sys.version_info[:3]))
    need(versions['mujoco']=='3.4.0' and versions['robosuite']=='1.4.1','use the reference simulator stack')
    return np,judge,opspace_matrices,versions


class Trace:
    """Observe the original wrapper. No extra step, forward or reset, and no control callback."""
    def __init__(self, env, judge, goals, guard):
        self.base, self.judge, self.goals, self.guard = env, judge, goals, guard
        self.frames = []

    def __getattr__(self,name):
        return getattr(self.base,name)

    @property
    def sim(self):
        return self  # forward is intercepted only at the verifier boundary

    @property
    def model(self):
        return self.base.sim.model

    @property
    def data(self):
        return self.base.sim.data

    def snapshot(self, stage):
        self.guard()
        env = self.base
        self.judge.check_sim_healthy(env)
        m,d = env.sim.model._model, env.sim.data._data
        target = m.body('akita_black_bowl_1_main').id
        tip = env.env.robots[0].eef_site_id
        pairs = {tuple(sorted((int(c.geom1),int(c.geom2)))) for c in d.contact}
        row = dict(stage=stage,time=float(d.time),qpos=d.qpos.tolist(),qvel=d.qvel.tolist(),
                   eef=d.site_xpos[tip].tolist(),target=d.xpos[target].tolist(),
                   pairs=[list(p) for p in sorted(pairs)],goal=bool(self.judge.eval_predicate_conjunction(env,self.goals)))
        need(bits(state(row)) == bits(env.get_sim_state()), 'flat state layout changed')
        self.frames.append(row)

    def set_init_state(self, vec):
        obs = self.base.set_init_state(vec)
        self.snapshot('restored')
        return obs

    def forward(self):
        self.base.sim.forward()
        self.snapshot('tick_'+str(len(self.frames)))

    def on_wait_complete(self,obs):
        result = self.base.on_wait_complete(obs)
        self.snapshot('handover')
        return result


def capture(jit,guard=lambda:None):
    guard()
    path,source,goals = inputs()
    with TemporaryDirectory() as tmp:
        np,judge,ops,versions = setup(Path(tmp),jit)
        guard()
        random.seed(SEED)
        np.random.seed(SEED)
        env = judge.make_deterministic_env(str(path),use_camera=False)
        try:
            m = env.sim.model._model
            need(not env.env.has_renderer and not env.env.has_offscreen_renderer and not env.env.use_camera_obs
                 and env.env.control_freq==20 and m.na==0,'not the no-camera control')
            shape = [int(m.nq),int(m.nv),int(m.ngeom)]
            # Geometry pair IDs and generalized coordinates require equal ordering.
            order = sha256(bytes(m.names)+b''.join(np.asarray(x,dtype='<i4').tobytes() for x in
                (m.jnt_type,m.jnt_bodyid,m.body_parentid,m.geom_bodyid,m.site_bodyid,m.actuator_trnid))).hexdigest()
            obs = Trace(env,judge,goals,guard)
            _, hand = judge.reset_and_handover(obs,np.asarray(source,dtype=np.float64),seed=SEED,goal_predicates=goals)
            need(bool(getattr(ops,'signatures',()))==(jit=='on'), 'controller path unverified')
            packet = dict(protocol=PROTOCOL,shape=shape,order=order,jit=jit,versions=versions,
                          frames=obs.frames,handover=hand)
        finally:
            env.close()
    guard()
    return validate(dict(packet=packet,receipt=pin(packet)))


def validate(doc):
    d = doc['packet']
    need(set(doc)=={'packet','receipt'} and doc['receipt']==pin(d) and
         set(d)=={'protocol','shape','order','jit','versions','frames','handover'},'bad receipt')
    need(pin(d['protocol'])==pin(PROTOCOL) and d['jit'] in ('on','off') and re.fullmatch('[a-f0-9]{64}',d['order']),
         'wrong protocol or topology')
    need(set(d['versions'])=={'python',*PACKAGES} and all(re.fullmatch(r'[0-9][0-9a-zA-Z.+_-]{0,47}',v)
         for v in d['versions'].values()), 'missing runtime versions')
    nq,nv,ng = d['shape']
    need(all(type(v) is int and v>0 for v in (nq,nv,ng)) and nq+nv==91,'dimensions')
    frames = d['frames']
    need(type(frames) is list and [r['stage'] for r in frames]==STAGES,'missing or reordered stage')
    for i,r in enumerate(frames):
        need(set(r)=={'stage','time','qpos','qvel','eef','target','pairs','goal'} and r['goal'] is False,
             'unexpected fields or premature goal')
        need(type(r['time']) is float and abs(r['time']-min(i,10)/20)<1e-10,'invalid simulator clock')
        for k,n in (('qpos',nq),('qvel',nv),('eef',3),('target',3)):
            need(type(r[k]) is list and len(r[k])==n and all(type(v) is float and math.isfinite(v) for v in r[k]),
                 'invalid numeric field')
        need(all(isinstance(p,list) and len(p)==2 and all(type(v) is int for v in p) and 0<=p[0]<p[1]<ng
                 for p in r['pairs']) and r['pairs']==[list(p) for p in sorted(set(map(tuple,r['pairs'])))],
             'invalid contact pairs')
    need(sha256(bits(state(frames[-1]))).hexdigest()==d['handover'],'handover binding')
    return doc


def anchors(doc):
    hand = validate(doc)['packet']['handover']
    return {k:hand==v for k,v in ANCHORS.items()}


def delta(x,y):
    def largest(k):
        return max(abs(a-b) for a,b in zip(x[k],y[k],strict=True))
    d = dict(stage=x['stage'],state_exact=bits(state(x))==bits(state(y)),
             time_exact=bits([x['time']])==bits([y['time']]),time_s=abs(x['time']-y['time']),
             qpos_max=largest('qpos'),qvel_max=largest('qvel'),
             eef_mm=math.dist(x['eef'],y['eef'])*1000,target_mm=math.dist(x['target'],y['target'])*1000,
             contacts_equal=x['pairs']==y['pairs'],goal_equal=x['goal']==y['goal'])
    for k in ('qpos','qvel','eef','target'):
        d[k+'_exact'] = bits(x[k])==bits(y[k])
    return d


METRICS = ('time_s','qpos_max','qvel_max','eef_mm','target_mm')


def compare(left,right):
    a,b = (validate(v)['packet'] for v in (left,right))
    need((a['shape'],a['order'])==(b['shape'],b['order']),'incompatible coordinate or contact IDs')
    records = [delta(x,y) for x,y in zip(a['frames'],b['frames'],strict=True)]
    def first(k):
        return next((r['stage'] for r in records if not r[k]),None)
    mismatch = {k:first(k) for k in records[0] if k.endswith(('_exact','_equal'))}
    return dict(schema='core-start-comparison-v1', key=KEY, identical_trace=not any(mismatch.values()),
                source_commitment_equal=True,restored_as_source=[sha256(bits(state(x['frames'][0]))).hexdigest()==
                    PROTOCOL['source'] for x in (a,b)],first_difference=mismatch,
                peak={k:max(r[k] for r in records) for k in METRICS},stages=records,
                handover_exact=a['handover']==b['handover'],references=[anchors(left),anchors(right)],
                jit=[a['jit'],b['jit']],versions=[a['versions'],b['versions']],
                receipts=[left['receipt'],right['receipt']])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    cmd = p.add_subparsers(dest='mode',required=True)
    c = cmd.add_parser('capture',help='one unscored simulator reset; output contains private state')
    c.add_argument('--jit',choices=('on','off'),required=True)
    c.add_argument('--out',type=Path,required=True)
    cmp = cmd.add_parser('compare',help='offline; no simulator or NumPy needed')
    cmp.add_argument('left',type=Path)
    cmp.add_argument('right',type=Path)
    cmp.add_argument('--require-match',action='store_true')
    cmp.add_argument('--text',action='store_true')
    args = p.parse_args()
    if args.mode=='capture':
        with os.fdopen(os.open(args.out,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as dest:
            doc = capture(args.jit)
            dest.write(canonical(doc)+b'\n')
        print(json.dumps(dict(receipt=doc['receipt'],references=anchors(doc))))
        return 0
    need(not args.left.samefile(args.right),'supply two distinct captures')
    d = compare(read(args.left),read(args.right))
    if args.text:
        print('Core first-start check, 20 Hz. One layout, no camera, no model.')
        print('JIT:',*d['jit'],'| exact trace:',d['identical_trace'],'| exact handover:',d['handover_exact'])
        print('First different flat state:',d['first_difference']['state_exact'] or 'none')
        print('Peak absolute differences:',d['peak'])
        print('Public handover matches:',*d['references'])
    else:
        print(json.dumps(d,sort_keys=True,allow_nan=False))
    return 2 if args.require_match and not d['identical_trace'] else 0


if __name__=='__main__':
    raise SystemExit(main())
