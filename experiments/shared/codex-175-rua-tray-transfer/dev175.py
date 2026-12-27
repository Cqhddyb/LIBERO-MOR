"""Estimate plausible rim dimensions from the two development RGB-D packets, never their transfer peers."""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from gate175 import HERE, ROOT, ROOMS, checked, encode, need, raw, save, sha, v

GATE = 'dce0517ce9771eac4b03c3afa46555abc0521b559d128aec1b663b53a7b92b4f'
SCRIPTS = ROOT/'scripts'
PINS = {'table_tool':'bb77fd4650103f127d89b88661c389bb4c1be6fc060686d802b518c40d1027c5',
        'stereo_tool':'ca114540c5525fc7ef282be6803d3cc428de01829244abec8b883ca69fa20192',
        'rgbd':'eb647da7dd657937329751d806becccd4e637ab6bb60b6b93c5c9f2bb41c5d40'}


@lru_cache(None)
def verified():
    for module,pin in PINS.items():
        need(sha(raw(SCRIPTS/f'vla_diag_atlas_{module}.py'))==pin,'sensor or calibration code drift')
    return checked(HERE/'gate.json',GATE)['rooms']


def isolated(source,room,i,worker):
    views = verified()[room]['captures'][i]['views']
    packet = v.payload(source/room,dict(init=i,views=views))
    env = {k:os.environ[k] for k in ('PATH','LD_LIBRARY_PATH') if k in os.environ}
    deps = [p for p in os.environ.get('PYTHONPATH','').split(os.pathsep) if p and Path(p).resolve()!=ROOT]
    env.update(PYTHONPATH=os.pathsep.join([str(SCRIPTS),*deps]),CUDA_VISIBLE_DEVICES='',PYTHONNOUSERSITE='1',
               OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')
    with tempfile.TemporaryDirectory() as tmp:
        before = time.monotonic_ns()
        child = subprocess.run([sys.executable,'-B',str(worker)],input=packet,cwd=tmp,env=env,
                               check=True,timeout=40,stdout=subprocess.PIPE)
        elapsed = time.monotonic_ns()-before
    need(0<len(child.stdout)<4096,'missing or excessive response')
    return child.stdout,elapsed


if __name__=='__main__':
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--run',type=Path,required=True)
    a = parser.parse_args()
    a.run.mkdir()
    for room in ROOMS:
        i = 0
        save(a.run/(room+'-lock.json'),sha(encode(verified()[room]['captures'][i]['views'])))
        data,elapsed = isolated(a.source.resolve(),room,i,HERE/'shapes175.py')
        save(a.run/(room+'.json'),dict(shapes=json.loads(data),ns=elapsed))
        print(room,data.decode().strip(),flush=True)
