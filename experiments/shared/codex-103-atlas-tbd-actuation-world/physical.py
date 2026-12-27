"""Codex 103. Reuse existing native commands; measure a physical fault before the next replan."""
from __future__ import annotations

import argparse
from functools import lru_cache
import gzip
import json
import math
import os
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-031-atlas'))
import native_table as base
from bank_audit import encode, need, sha
from native_reset import configure, save
from reset_census import prior
from vla_diag_atlas_session import Trial, episode

PROTOCOL = 'codex-103-atlas-tbd-actuation-world-v1'
SOURCE = 'd04a1b930b3fdfce0635bdec5faa3c291889cf2ac10bc9d5213c27f66b135b3e'
MODES = ('shoulder','lateral_push')
START, LAST, TICKS = 37, 48, base.TICKS
WINDOW = slice(START-1,LAST)


@lru_cache(maxsize=1)
def references():
    raw = (base.HERE/'native_table.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==SOURCE,'wrong historical outcomes')
    data = json.loads(raw)
    need(base.recover(b''.join(encode(r)+b'\n' for r in data['rows']))==data,'source does not reproduce')
    return [(t,r) for t,r in zip(base.JOBS,data['rows'],strict=True) if t.condition=='clean']


def trial(index,mode):
    need(type(index) is int and 0<=index<20 and mode in MODES,'outside paired panel')
    old = references()[index][0]
    return Trial(old.scene_id,old.init,old.goal,mode)


def plan():
    jobs = []
    for i,(old,ref) in enumerate(references()):
        for mode in MODES:
            t = trial(i,mode)
            key = sha(encode([PROTOCOL,ref['key'],mode,START,LAST,1]))
            need(t.prompt==old.prompt and t.language is None,'policy-visible condition')
            jobs.append(dict(slot=len(jobs),reference_index=i,reference_key=ref['key'],key=key,
                             init=t.init,goal=t.goal,mode=mode))
    need(len({j['key'] for j in jobs})==len(jobs)==40 and {j['init'] for j in jobs[:8]}=={1},'roster drift')
    return dict(protocol=PROTOCOL,clean_panel=SOURCE,identity=base.locked()['identity'],steps=TICKS,
                replan_steps=12,hz=20,trigger=START,compare_through=LAST,thresholds=dict(j2_rad=.001,xyz_m=.01),
                jobs=jobs)


@lru_cache(maxsize=1)
def locked():
    value = plan()
    need(value==json.loads((HERE/'plan.json').read_bytes()),'unregistered plan')
    return value


def store(path,value):
    with path.open('xb') as f:
        f.write(gzip.compress(encode(value)+b'\n',mtime=0))


def read(path):
    raw = gzip.decompress(path.read_bytes())
    obj = json.loads(raw)
    need(raw == encode(obj)+b'\n','noncanonical record')
    return obj


def commands(x):
    arr = np.asarray(x,dtype='<f4')
    need(arr.shape==(TICKS,7) and np.isfinite(arr).all() and np.abs(arr).max()<=1,'invalid commands')
    return arr


def verify_stream(actions,physical,detail):
    a = commands(actions)
    states = detail['states']
    need(sha(a.tobytes())==physical['commands_sha256'] and len(states)==TICKS and
         sha(encode(states))==physical['states_sha256'] and states[-1]==physical['end'],'stream digest drift')
    for name,shape in [('xyz',(LAST,3)),('j2_rad',(LAST,))]:
        v = np.asarray(detail[name],dtype=float)
        need(v.shape==shape and np.isfinite(v).all(),'unmeasured trajectory')
    return a


def actuation(stats,mode,strength):
    shoulder = mode=='shoulder'
    n = 6 if shoulder else 1
    need(mode in MODES and stats['mode']==mode and stats['ticks']==TICKS and stats['substeps']==25 and
         stats['triggers']==list(range(START,START+n)) and stats['J2_modulations']==(150 if shoulder else 0)
         and stats['push_substeps']==(0 if shoulder else 25), 'wrong dose schedule')
    mass, force = stats['body_mass_kg'], stats['force_y_N']
    need(mass>0 and math.isfinite(mass) and abs(force)==(0 if shoulder else mass*18*strength),'wrong force')
    request, sent = stats['max_abs_requested_Nm'],stats['max_abs_sent_Nm']
    need((request>0 if shoulder else request==0) and math.isclose(sent,request*(.8 if strength else 1.))
         and math.isclose(stats['max_abs_torque_delta_Nm'],request-sent,abs_tol=1e-10),'wrong J2 torque')


def cpu_run(folder,t,a,*,strength=1):
    need(os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU only')
    folder.mkdir()
    with (folder/'episode.bddl').open('xb') as f:
        f.write(t.scene.compile(t.init,t.goal)[1].encode())
    env = base.sim.handover_from(t,folder,None,base.camera())
    try:
        kwargs = dict(capture_until=LAST)
        if t.condition in MODES:
            kwargs.update(physics_start=START,strength=strength)
        actual,phys,detail,online = episode(env,t,TICKS,replay=a,**kwargs)
        need(online is None and actual.tobytes()==a.tobytes(),'replay commands changed')
        verify_stream(actual,phys,detail)
        return phys,detail
    finally:
        env.close()


def verify_controls(doc):
    need(doc['protocol']==PROTOCOL and doc['plan']==sha(encode(locked())) and len(doc['rows'])==20,
         'control roster')
    for (t,r),record in zip(references(),doc['rows'],strict=True):
        need(record['key']==r['key'] and record['replay']==r['replay'],'reference binding')
        verify_stream(record['actions'],r['physical'],record['detail'])
    need(set(doc['zero'])==set(MODES),'both placebos required')
    for mode,stats in doc['zero'].items():
        actuation(stats,mode,0)
    return doc


def controls(source,out):
    out.mkdir(parents=True)
    need(configure(out)==prior()['stack'],'changed physics stack')
    rows,zero = [],{}
    for i,(t,r) in enumerate(references()):
        a = np.load(source/r['key']/'actions.npy',allow_pickle=False)
        need(a.dtype==np.float32 and sha(commands(a).tobytes())==r['physical']['commands_sha256'],'wrong saved commands')
        p,detail = cpu_run(out/str(i),t,a)
        need(p==r['physical'] and sha(encode(p))==r['replay'],'clean CPU replay drift')
        if i==0:
            for mode in MODES:
                test,raw = cpu_run(out/('zero-'+mode),trial(i,mode),a,strength=0)
                stats = test['actuation']
                actuation(stats,mode,0)
                need(dict(test,actuation=None)==p and all(raw[k]==v for k,v in detail.items()),'zero altered physics')
                zero[mode] = stats
        rows.append(dict(key=r['key'],actions=a.tolist(),detail=detail,replay=sha(encode(p))))
        print('CLEAN REPLAY',i,t.init,t.goal,flush=True)
    doc = dict(protocol=PROTOCOL,plan=sha(encode(locked())),rows=rows,zero=zero)
    store(out/'controls.json.gz',verify_controls(doc))


def effect(ref,record):
    """Do not attribute a change to physics after a policy could change its commands."""
    mode = record['job']['mode']
    need(record['job']['reference_key']==ref['key'],'wrong control')
    a,b = map(lambda r:commands(r['actions']), (ref,record))
    old,new = ref['detail'],record['detail']
    reasons = []
    if old['states'][:START-1]!=new['states'][:START-1]:
        reasons.append('pretrigger_state_mismatch')
    if a[:LAST].tobytes()!=b[:LAST].tobytes():
        reasons.append('commands_mismatch_through_48')
    if new['target_touched_before_trigger']:
        reasons.append('early_target_contact')
    def delta(name):
        return np.asarray(new[name])[WINDOW]-np.asarray(old[name])[WINDOW]
    j = float(np.max(np.abs(delta('j2_rad'))))
    x = float(np.max(np.linalg.norm(delta('xyz'),axis=1)))
    if (j<.001 if mode=='shoulder' else x<.01):
        reasons.append('insufficient_effect')
    first = next((i for i in range(LAST+1,TICKS+1) if a[i-1].tobytes()!=b[i-1].tobytes()),None)
    return dict(status='invalid' if reasons else 'eligible',reasons=reasons,
                max_j2_mrad=round(j*1000,6),max_target_mm=round(x*1000,6),first_changed_after_window=first)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group(required=True)
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--controls',type=Path,help='031 AT08s archived work directory')
    mode.add_argument('--check',type=Path)
    ap.add_argument('--out',type=Path)
    args=ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json',plan())
    print('plan',sha(encode(locked())),flush=True)
    if args.controls:
        need(args.out is not None,'new output required')
        controls(args.controls,args.out)
    if args.check:
        doc=verify_controls(read(args.check))
        print('controls',len(doc['rows']),'zero',list(doc['zero']),sha(args.check.read_bytes()))
