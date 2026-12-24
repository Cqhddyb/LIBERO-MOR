"""09b. Fixed first-seed control/update panel. Runs three ordinary self-checks with motion enabled."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from factor_integrity import digest_file, require
from factor_model import BACKBONE
from smolvla_external import INTERFACE

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[2]/'scripts'
sys.path.insert(0,str(SCRIPTS))
import vla_diag as v
from vla_diag_compare import compare_runs, verified
from vla_diag_motion import motion_report

FITS = '2a1cc2646d5e444c4817e21c397abb7464f3964da19ca91cbff1065c654fb6cb'
ADAPTER = '2e17dc38c7e103a5ba34b5da0ebe9efa33c648c76634dfc2769b3474263e560d'
ASSETS = '38f3617c93fe95c812bca398d542252b1ff891d5690a2498db2d1eb3ba00c706'
ARMS = ('zero','A0D0','A0D1')
PAIRS = (('zero','A0D0'),('zero','A0D1'),('A0D0','A0D1'))


def weights():
    fp = HERE/'factor_training.json'
    require(digest_file(fp)==FITS and digest_file(HERE/'factor_policy.py')==ADAPTER,'Unrecognized fit or worker')
    fitted = {r['arm']:s['weights'] for r in json.loads(fp.read_bytes())['runs']
              for s in r['snapshots'] if r['arm'] in ARMS and r['seed']==60701 and s['step']==1200}
    result = dict(zero=BACKBONE['model.safetensors'],**fitted)
    require(tuple(result)==ARMS and len(set(result.values()))==3,'Control set')
    return result


def identity(arm):
    return dict(file_sha256=ADAPTER,interface=dict(INTERFACE,name='SmolVLA-dev-A0',revision=weights()[arm]))


def environment(root,arm):
    pins = weights()
    require(arm in ARMS, 'Unregistered condition')
    env = dict(os.environ,SMOLVLA_LIBERO=str(root/'base'),DIAG_ROUTE='A0',DIAG_SHA256=pins[arm])
    env.pop('DIAG_SNAPSHOT',None)
    if arm!='zero':
        env['DIAG_SNAPSHOT'] = str(root/arm/'weights-1200.safetensors')
    return env


def verify_tasks():
    import yaml
    cfg = yaml.safe_load((Path(os.environ['LIBERO_CONFIG_PATH'])/'config.yaml').read_bytes())
    eps,nc = v.selection('core',v.contract(INTERFACE))
    keys = [e for e in eps if e['init_index']==4 and e['probe']=='s0']
    require(len(keys)==len({e['task_uid'] for e in keys})==20 and not nc and
            all(e['suite']!='libero_object' or 0<=e['suite_task_index']<7 for e in keys),'Asset allowlist')
    digest = sha256()
    for e in keys:
        for name,ext in [('bddl_files','.bddl'),('init_states','.pruned_init')]:
            raw = (Path(cfg[name])/e['suite']/(e['task_name']+ext)).read_bytes()
            digest.update(sha256(raw.replace(b'\r\n',b'\n') if name=='bddl_files' else raw).digest())
    require(digest.hexdigest()==ASSETS,'BDDL or initialization mismatch')


def preflight(root, gpus):
    require(__debug__ and len(set(gpus))==len(gpus)==3 and min(gpus)>=0, 'Three separate devices required')
    verify_tasks()
    require(shutil.disk_usage(root).free>=100*(1<<30),'Insufficient space')
    models = {subprocess.check_output(['nvidia-smi','-i',str(g),'--query-gpu=name,driver_version',
                                       '--format=csv,noheader'],text=True,timeout=20).strip() for g in gpus}
    require(len(models)==1 and next(iter(models)).split(',')[0] in ('NVIDIA GeForce RTX 5090',
            'NVIDIA GeForce RTX 5090 D'), 'Hardware drift')
    for name,digest in BACKBONE.items():
        require(digest_file(root/'base'/name)==digest,'Missing or changed processor or base')
    for arm,w in weights().items():
        if arm!='zero':
            require(digest_file(root/arm/'weights-1200.safetensors')==w,'Changed update')
    print('CHECKPOINTS_OK',next(iter(models)),flush=True)


def verify_bundle(path,arm,split):
    card,rows = verified(path)
    meta = card['provenance']
    require(meta['split']==split and meta['adapter']==identity(arm) and meta['nc']=={} and
            len(rows)==(560 if split=='core' else 2), 'Wrong bundle')
    motion = motion_report(rows,card)
    require(motion['status']=='observed','Missing motion instrumentation')
    return card,rows,motion


def audit_panel(out,split):
    verified_cards, handovers = {}, {}
    for arm in ARMS:
        card,rows,motion = verify_bundle(out/arm,arm,split)
        for row in rows:
            uid = row['episode_id']
            require(handovers.setdefault(uid,row['handover_state_sha256'])==row['handover_state_sha256'],
                    'Unmatched handovers')
        verified_cards[arm] = dict(card=card['card_sha256'],motion=v.canonical_json_sha256(motion))
    return verified_cards


def run_one(args,arm,gpu,phase):
    require(shutil.disk_usage(args.out).free >= 100*(1<<30), 'Insufficient space')
    command = [sys.executable,'-u',str(SCRIPTS/'vla_diag.py'),'check' if phase=='check' else 'run',
               '--adapter',str(HERE/'factor_policy.py'),'--worker-python',args.worker_python,
               '--gpu',str(gpu),'--split','core' if phase=='check' else phase]
    log = args.out/f'{phase}-{arm}.log'
    if phase!='check':
        command.extend(['--motion','--out',str(args.out/phase/arm)])
    with log.open('xb') as f:
        subprocess.run(command,env=environment(args.inputs,arm),stdout=f,check=True)
    if phase=='check':
        plan = json.loads(log.read_bytes())
        require(plan['applicable']==560 and not plan['nc'] and plan['physical_runs']==0 and
                plan['adapter']==identity(arm),'Not the intended interface')
    print('DONE',phase,arm,flush=True)


def run(args):
    preflight(args.inputs,args.gpus)
    args.out.mkdir(parents=True,exist_ok=False)
    for phase in ('check','smoke','core'):
        print('START',phase,flush=True)
        with ThreadPoolExecutor(max_workers=3) as pool:
            tasks = [pool.submit(run_one,args,a,g,phase) for a,g in zip(ARMS,args.gpus,strict=True)]
            for task in tasks:
                task.result()
        if phase=='check':
            if args.check_only:
                return
        else:
            ids = audit_panel(args.out/phase,phase)
            v.save(args.out/(phase+'-receipts.json'),ids)
            print('ACCEPTED',phase,flush=True)
        time.sleep(8)
    for before,after in PAIRS:
        report = compare_runs(args.out/'core'/before,args.out/'core'/after)
        require(report['common']==560,'Incomplete common support')
        v.save(args.out/(before+'-to-'+after+'.json'),report)
    print('COMPLETE 3x560, 3x2 smoke separate',flush=True)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inputs',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--worker-python',required=True)
    p.add_argument('--gpus',type=int,nargs=3,required=True)
    p.add_argument('--check-only',action='store_true')
    run(p.parse_args())
