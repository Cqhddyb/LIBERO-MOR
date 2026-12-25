"""Linux-only single-GPU guard. Bind EGL before importing a simulator or loading a model."""
from __future__ import annotations

from contextlib import contextmanager
import ctypes as ct
import os
import re
from pathlib import Path
import subprocess
import sys

SHARED = Path(__file__).resolve().parents[1]/'experiments/shared'


def unique_egl(mapping, expected_bus, observed_bus):
    def bus(x):
        m=re.fullmatch(r'([0-9a-fA-F]{4,8}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})[.]([0-7])',x)
        if not m:
            raise ValueError('Invalid PCI address')
        return tuple(int(t,16) for t in m.groups())
    if bus(expected_bus)!=bus(observed_bus) or len(mapping)!=1 or list(mapping.values())!=[0]:
        raise RuntimeError('Cannot bind the requested physical device uniquely to CUDA and EGL')
    return next(iter(mapping))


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
        uuid=smi('--query-gpu=uuid')
        if not re.fullmatch(r'GPU-[0-9a-fA-F-]{36}',uuid):
            raise RuntimeError('Unrecognized GPU identifier')
        os.environ.update(CUDA_DEVICE_ORDER='PCI_BUS_ID',CUDA_VISIBLE_DEVICES=uuid,MUJOCO_GL='egl',
                          PYOPENGL_PLATFORM='egl',__GL_THREADED_OPTIMIZATIONS='0')
        sys.path.insert(0,str(SHARED/'vla-diag-multimodel-and-pace'))
        from expansion_contract import _egl_cuda_ordinals
        driver=ct.CDLL('libcuda.so.1')
        count=ct.c_int()
        bus=ct.create_string_buffer(80)
        if (driver.cuInit(0)!=0 or driver.cuDeviceGetCount(ct.byref(count))!=0 or count.value!=1
                or driver.cuDeviceGetPCIBusId(bus,len(bus),0)!=0):
            raise RuntimeError('Require one usable CUDA device')
        egl=unique_egl(_egl_cuda_ordinals(),smi('--query-gpu=pci.bus_id'),bus.value.decode('ascii'))
        # robosuite checks EGL ordinals against a numeric mask. Bind explicitly;
        # the policy subprocess receives the verified physical UUID separately.
        os.environ['ATLAS_POLICY_DEVICE']=uuid
        os.environ.update(MUJOCO_EGL_DEVICE_ID=str(egl),CUDA_VISIBLE_DEVICES='')
        yield egl
    finally:
        os.close(fd)
