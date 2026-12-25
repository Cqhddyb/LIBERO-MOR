"""Calibrated public RGB-D sensor for Atlas tools, isolated from native RGB ranks.

Image convention: top-left pixel centre (0,0), +x right, +y down, +z forward.
Depth is optical z in metres. No instance IDs, segmentation or simulator objects.
"""
from __future__ import annotations

import ctypes as ct
from hashlib import sha256
import math
import os

import numpy as np

SIZE = 256
CAMERAS = ('agentview', 'robot0_eye_in_hand')
FIELDS = {'color': ((SIZE,SIZE,3),'uint8'), 'depth': ((SIZE,SIZE),'float32'),
          'K': ((3,3),'float64'), 'T': ((4,4),'float64'),
          'eef_xyzw': ((7,),'float64'), 'fingers': ((2,),'float64')}


def check(ok, msg):
    if not ok: raise ValueError(msg)


def software_device():
    """Select only the software EGL device, not an ordinal guessed from CUDA."""
    require = dict(CUDA_VISIBLE_DEVICES='', LIBGL_ALWAYS_SOFTWARE='1', GALLIUM_DRIVER='llvmpipe',
                   MUJOCO_GL='egl', PYOPENGL_PLATFORM='egl',
                   __EGL_VENDOR_LIBRARY_FILENAMES='/usr/share/glvnd/egl_vendor.d/50_mesa.json')
    check(all(os.environ.get(k)==v for k,v in require.items()),'software-only EGL required')
    from mujoco.egl import egl_ext as egl
    lib = ct.CDLL('libEGL.so.1')
    lib.eglGetProcAddress.restype = ct.c_void_p
    addr = lib.eglGetProcAddress(b'eglQueryDeviceStringEXT')
    check(addr,'EGL device extensions unavailable')
    query = ct.CFUNCTYPE(ct.c_char_p,ct.c_void_p,ct.c_int)(addr)
    eligible = [i for i,dev in enumerate(egl.eglQueryDevicesEXT())
                if b'EGL_MESA_device_software' in (query(dev,0x3055) or b'').split()]
    check(len(eligible)==1,'software device not uniquely identified')
    os.environ['MUJOCO_EGL_DEVICE_ID'] = str(eligible[0])


def validate(view):
    check(set(view)==set(FIELDS),'unexpected or missing sensor')
    for k,(shape,dtype) in FIELDS.items():
        v = view[k]
        check(type(v) is np.ndarray and v.shape==shape and v.dtype==np.dtype(dtype)
              and np.isfinite(v).all(),'sensor format: '+k)
    K,T = view['K'],view['T']
    c=(SIZE-1)/2
    check(K[0,0]>0 and np.array_equal(K,[[K[0,0],0,c],[0,K[0,0],c],[0,0,1]]),'pinhole intrinsics')
    R=T[:3,:3]
    check(np.array_equal(T[3],[0,0,0,1]) and np.linalg.det(R)>0 and
          np.allclose(R.T@R,np.eye(3),rtol=0,atol=1e-8),'optical-to-world transform')
    check(np.all(view['depth']>0) and np.std(view['color'])>1.,'empty image or bad depth')
    check(abs(np.linalg.norm(view['eef_xyzw'][3:])-1.)<1e-5,'invalid wrist orientation')


def cloud(view):
    validate(view)
    K,T = view['K'],view['T']
    grid = np.indices((SIZE,SIZE),dtype=float)[::-1].transpose(1,2,0)
    xy = (grid-K[:2,2])/K[0,0]
    z = view['depth'][...,None]
    return np.concatenate((xy*z,z),axis=-1) @ T[:3,:3].T + T[:3,3]


def measure(view):
    points = cloud(view)
    T,K = view['T'],view['K']
    rays = ((points-T[:3,3]) @ T[:3,:3]) @ K.T
    px = rays[:,:,:2] / rays[:,:,2:]
    grid = np.indices((SIZE,SIZE))[::-1].transpose(1,2,0)
    err = float(np.max(abs(px-grid)))
    check(err<1e-5,'reprojection mismatch')
    return dict(fields={k:sha256(view[k].tobytes()).hexdigest() for k in FIELDS},
                roundtrip_px=err,valid_depth=int((view['depth']>0).sum()))


def observe(env, camera, renderer):
    """Trusted camera publisher. Do not call this in the external tool process."""
    import mujoco as mj
    from OpenGL import GL
    check(camera in CAMERAS,'camera not allowed')
    check(b'llvmpipe' in (GL.glGetString(GL.GL_RENDERER) or b''),'unexpected GL implementation')
    m,d = env.sim.model._model,env.sim.data._data
    opt = mj.MjvOption()
    opt.geomgroup[:]=0
    opt.geomgroup[1]=1
    opt.sitegroup[:]=0
    renderer.update_scene(d,camera=camera,scene_option=opt)
    renderer.disable_depth_rendering()
    rgb = renderer.render().copy()
    renderer.enable_depth_rendering()
    try:
        depth = renderer.render().copy()
    finally:
        renderer.disable_depth_rendering()
    idx=m.camera(camera).id
    f=SIZE/(2*math.tan(math.radians(float(m.cam_fovy[idx]))/2))
    c=(SIZE-1)/2
    K=np.array([[f,0,c],[0,f,c],[0,0,1.]])
    T=np.eye(4)
    T[:3,:3]=d.cam_xmat[idx].reshape(3,3) @ np.diag([1.,-1.,-1.])
    T[:3,3]=d.cam_xpos[idx]
    # Check renderer and recorded optical axes separately from inversion arithmetic.
    eyes=list(renderer.scene.camera)
    for field, expected in [('pos',T[:3,3]),('forward',T[:3,2]),('up',-T[:3,1])]:
        actual=np.mean([getattr(eye,field) for eye in eyes],axis=0)
        check(np.allclose(actual,expected,rtol=0,atol=2e-6),'camera transform: '+field)
    obs=env.env._get_observations()
    v=dict(color=rgb, depth=depth, K=K, T=T,
           eef_xyzw=np.asarray(np.r_[obs['robot0_eef_pos'],obs['robot0_eef_quat']],float),
           fingers=np.array(obs['robot0_gripper_qpos'],float))
    validate(v)
    return v
