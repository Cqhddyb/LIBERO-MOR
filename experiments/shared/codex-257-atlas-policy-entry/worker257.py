"""Reference-class worker gate. No simulator, real image, or task instruction is supplied."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera257 as cam
from camera257 import digest, encode, need, write, load
from vla_diag_atlas_session import policy_worker

MACHINE = ('NVIDIA GeForce RTX 4090','595.84')
LIB = '0492c3f74813a40f6417785bcfbeff4804def1222d321275b405768c61443c39'
ROLE = 'bec87c85e9ecdccadba0dd3c8e0d9ee60c29c45642c10d39ed7b88c4bac9fc90'
HW = digest(encode(MACHINE))
SYNTHETIC = dict(kind='synthetic-reference-v1', device=HW, implementation=cam.ADAPTER_HASH,
                 revision=cam.INTERFACE['revision'], runtime=LIB, files=ROLE, reset_seed=60500,
                 real_calls=0, generated_calls=2)


def pin(doc):
    return digest(encode(doc))


def release(path,expected,presented,root):
    need(not root.exists() and not root.is_symlink(), 'not an empty ticket')
    need(not path.is_symlink() and path.is_file() and path.read_bytes() == encode(expected)+b'\n'
         and presented == pin(expected), 'no matching external grant')


def device(index,uuid):
    raw = subprocess.check_output(['nvidia-smi','-i',str(index),'--query-gpu=uuid,name,driver_version',
                                   '--format=csv,noheader,nounits'],text=True,timeout=12)
    need(raw.strip().split(', ') == [uuid,*MACHINE] and os.environ['ATLAS_POLICY_DEVICE'] == uuid,
         'different worker class, driver or bound device')
    cam.visible(index,set())


def warm(client,gpu):
    return cam.synthetic(client,lambda:cam.visible(gpu,{client.proc.pid}))


def validate(document):
    need(type(document) is dict and set(document) == {'reservation','profile'} and
         document['reservation'] == pin(SYNTHETIC),'not a synthetic B receipt')
    return dict(ledger=pin(document),profile=cam.check_profile(document['profile']),
                real_calls=0, synthetic_calls=2, score=None)


def run(a):
    release(cam.HERE/'worker-release.json',SYNTHETIC,a.release,a.out)
    need(digest(cam.ADAPTER.read_bytes()) == cam.ADAPTER_HASH and os.environ.get('CUDA_VISIBLE_DEVICES') == ''
         and os.environ['HF_HUB_OFFLINE'] == os.environ['TRANSFORMERS_OFFLINE'] == '1', 'offline setup')
    a.out.mkdir(mode=0o700)
    write(a.out/'attempt.json',SYNTHETIC)
    with cam.exclusive_device(a.gpu):
        device(a.gpu,a.device)
        with policy_worker(cam.ADAPTER,a.worker_python,a.dependencies) as client:
            synthetic = warm(client,a.gpu)
        device(a.gpu,a.device)
    need(not {'libero','robosuite','mujoco','torch'}.intersection(sys.modules), 'unexpected host import')
    doc = dict(reservation=a.release,profile=synthetic)
    card = validate(doc)
    write(a.out/'receipt.json',doc)
    write(a.out/'complete.json',card)
    return card


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check',type=Path)
    mode.add_argument('--out',type=Path)
    mode.add_argument('--validate-only',action='store_true')
    p.add_argument('--gpu',type=int)
    for name in ('device','dependencies','worker-python','release'):
        p.add_argument('--'+name)
    a = p.parse_args()
    if a.out:
        need(all((a.gpu is not None,a.device,a.worker_python,a.dependencies,a.release)), 'missing argument')
        result = run(a)
    elif a.check:
        result = validate(load(a.check.read_bytes()))
    else:
        result = dict(reservation=pin(SYNTHETIC),score=None,actual_calls=0)
    print(encode(result).decode())
