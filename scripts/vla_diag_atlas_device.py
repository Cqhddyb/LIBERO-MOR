"""Linux-only single-GPU guard. Bind EGL before importing a simulator or loading a model."""
from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'


@contextmanager
def exclusive_device(gpu):
    import fcntl
    if type(gpu) is not int or gpu < 0 or {'libero','mujoco','robosuite','torch'} & sys.modules.keys():
        raise RuntimeError('Select an idle device before importing CUDA or simulation code')
    fd = os.open(f'/tmp/vla-diag-{os.getuid()}-gpu{gpu}.lock',os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def smi(key):
            return subprocess.check_output(['nvidia-smi','-i',str(gpu),'--format=csv,noheader,nounits',key],
                                           text=True,timeout=15).strip()
        mem,util = map(int,smi('--query-gpu=memory.used,utilization.gpu').split(','))
        if mem >= 100 or util != 0 or smi('--query-compute-apps=pid'):
            raise RuntimeError('GPU is not idle')
        os.environ.update(CUDA_DEVICE_ORDER='PCI_BUS_ID',CUDA_VISIBLE_DEVICES=str(gpu),MUJOCO_GL='egl',
                          PYOPENGL_PLATFORM='egl',__GL_THREADED_OPTIMIZATIONS='0')
        sys.path.insert(0,str(SHARED/'vla-diag-multimodel-and-pace'))
        from expansion_contract import resolve_egl_device
        egl = resolve_egl_device(gpu)
        os.environ.update(MUJOCO_EGL_DEVICE_ID=str(egl),CUDA_VISIBLE_DEVICES='')
        yield egl
    finally:
        os.close(fd)
