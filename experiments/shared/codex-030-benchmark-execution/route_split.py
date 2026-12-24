"""08b: one pinned upper model on one GPU, fixed expert and EGL on another; development only."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]/'scripts'))
from vla_diag_route import DUAL, audit, card, canonical, grid, reference, require, sha
from route_worker import pin
from routing import Fork, MENU_SHA, PROMPT, SEED, TICKS, ask, other, queries
from run_dev import Client, child, dump, idle, smi
import run_fork as physical


def check_roles(lines, low, high, render_pid, expert_pid, upper_pid):
    expected = [(low,render_pid,'G'),(low,expert_pid,'C'),(high,upper_pid,'C')]
    require(low != high and len({render_pid,expert_pid,upper_pid}) == 3, 'Distinct roles required')
    seen = []
    for line in lines.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        g,pid,kind,*_ = line.split()
        if pid.isdigit() and (int(g) in (low,high) or int(pid) in (render_pid,expert_pid,upper_pid)):
            seen.append((int(g),int(pid),kind))
    require(sorted(seen) == sorted(expected), 'Unexpected compute, occupancy or graphics binding')


@contextmanager
def devices(low, high):
    import fcntl
    require(__debug__ and min(low, high) >= 0 and low != high, 'Two GPUs required')
    with ExitStack() as stack:
        for gpu in sorted((low, high)):
            fd = os.open(f'/tmp/vla-diag-{os.getuid()}-gpu{gpu}.lock', os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
            stack.callback(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            idle(gpu)
            require(smi('-i',str(gpu),'--query-gpu=name','--format=csv,noheader') == 'NVIDIA GeForce RTX 5090',
                    'Unexpected hardware')
        os.environ.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=str(low), MUJOCO_GL='egl',
                          PYOPENGL_PLATFORM='egl', __GL_THREADED_OPTIMIZATIONS='0')
        egl = physical.resolve_egl_device(low)
        os.environ.update(CUDA_VISIBLE_DEVICES='', MUJOCO_EGL_DEVICE_ID=str(egl))
        idle(low)
        idle(high)
        yield egl


@contextmanager
def upper(gpu, python, size, checkpoint):
    env = {k:os.environ[k] for k in ('HOME','PATH','LD_LIBRARY_PATH','OMP_NUM_THREADS','MKL_NUM_THREADS',
                                    'OPENBLAS_NUM_THREADS','TMPDIR') if k in os.environ}
    env.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=str(gpu), HF_HUB_OFFLINE='1',
               TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false', PYTHONDONTWRITEBYTECODE='1',
               PYTHONNOUSERSITE='1', PYTHONPATH=os.environ.get('Q_MODULES',''))
    client = Client()
    left,right = socket.socketpair()
    with left,right:
        left.settimeout(480)
        args = [python,str(HERE/'route_worker.py'),str(right.fileno()),size,str(checkpoint),PROMPT]
        proc = client.proc = subprocess.Popen(args,env=env,pass_fds=(right.fileno(),),stdin=subprocess.DEVNULL)
        right.close()
        try:
            with left.makefile('rwb') as client.io:
                client.info = client.read()
                yield client
        finally:
            left.close()
            try:
                rc = proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
        require(rc == 0, 'Unclean upper shutdown')


def branch(args, egl, pi, vlm, path, state, key, site, root, force=None):
    dest = root/('online' if force is None else 'opposite')
    dest.mkdir()
    require(pi.reset(SEED) == 0, 'Stale expert queue')
    ctrl = Fork(site,pi.step,vlm.query,force)
    def step(obs):
        if obs['steps'] == 0:
            check_roles(smi('pmon','-c','1','-s','m'),args.low,args.high,os.getpid(),pi.proc.pid,vlm.proc.pid)
        return ctrl(obs)
    row,raw,executed = physical.measure(path,state,site,step,egl)
    n = site['t']//5
    require(ctrl.n == TICKS and ctrl.skills == [site['base']]*n + [ctrl.choice]*(TICKS//5-n), 'Skill history')
    checks = physical.check_actions(site,row,raw,executed)
    np.savez(dest/'actions.npz',raw=raw,executed=executed)
    dump(dest/'gpu.json',row)
    dump(dest/'skills.json',ctrl.skills)
    np.save(dest/'rgb.npy',ctrl.rgb,allow_pickle=False)
    subprocess.run([sys.executable,physical.__file__,'replay',key,str(dest)],check=True,
                   env=dict(os.environ,CUDA_VISIBLE_DEVICES=''))
    require(audit.read(dest/'cpu.json') == row, 'CPU mismatch')
    row.update(**checks,skill=ctrl.choice,rgb=sha(ctrl.rgb.tobytes()),cpu_exact=True,
               same_device=False,split_attested=True)
    print('CPU_VERIFIED',key,dest.name,flush=True)
    return row, ctrl


def private_audit(root):
    sites = grid()
    require({p.name for p in root.iterdir() if p.is_dir()} == sites.keys(), 'Incomplete or extra sites')
    for key in sites:
        require(set(audit.read(root/key/'pair.json')) == {'online','opposite'}, 'Unexpected roles')
    pairs = {k:audit.private_row(root/k,s) for k,s in sites.items()}
    ledger = dict(track=DUAL,formal_n=0,workers=audit.read(root/'workers.json'),pairs=pairs)
    report = card(ledger)
    require(report['physical_branches']==24 and report['control_calls']==12 and report['shadow_calls']==132,
            'Grid drift')
    return ledger


def run(args):
    ref = reference()
    require(sha(Path(os.environ['PI_GATE']).read_bytes()) ==
            '50548b4f93f92c0ab731b0b721e5ee974d071e68bedcdf9ee96b541e800ae07d', 'Pi gate')
    old = ref['workers']
    rev = pin()['revision'] if args.size=='8b' else physical.PINS['qwen']['revision']
    expected = dict(old,vlm=dict(old['vlm'],revision=rev))
    args.out.mkdir(parents=True,exist_ok=False)
    with devices(args.low,args.high) as egl:
        sources = {idx:physical.assets(idx) for idx in (3,4)}
        with child(args.low,args.pi_python) as pi, upper(args.high,args.vlm_python,args.size,args.checkpoint) as vlm:
            w = dict(pi=pi.info,vlm=vlm.info,menu=MENU_SHA)
            require(canonical(w) == canonical(expected), 'Unexpected runtime')
            dump(args.out/'workers.json',w)
            print('READY',args.size,flush=True)
            for key,site in grid().items():
                path, states = sources[site['idx']]
                root = args.out/key
                root.mkdir()
                opts = (args,egl,pi,vlm,path,states[site['init']],key,site,root)
                first,ctrl = branch(*opts)
                calls = [ctrl.call] + [ask(vlm.query,ctrl.rgb,*q) for q in queries(site['case'])
                                       if q != (site['primary'],False,False)]
                dump(root/'calls.json',calls)
                second,_ = branch(*opts,force=other(first['skill']))
                require(all(first[k]==second[k] for k in ('handover','prefix','raw_prefix','spot','rgb')),
                        'Unmatched prefixes')
                dump(root/'pair.json',dict(online=first,opposite=second))
                pair = audit.private_row(root,site)
                for r in ('online','opposite'):
                    old_branch, = [ref['pairs'][key][role] for role in ('online','opposite')
                                   if ref['pairs'][key][role]['skill']==pair[r]['skill']]
                    require(canonical(pair[r])==canonical(dict(old_branch,same_device=False,split_attested=True)),
                            'Expert behavior differs from single-device control')
    print('AUDITED',args.size,dump(args.out/'ledger.json',private_audit(args.out)),flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('low','high'):
        p.add_argument('--'+name,type=int,required=True)
    p.add_argument('--size',choices=('2b','8b'),required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--checkpoint',type=Path,required=True)
    p.add_argument('--pi-python',required=True)
    p.add_argument('--vlm-python',required=True)
    run(p.parse_args())
