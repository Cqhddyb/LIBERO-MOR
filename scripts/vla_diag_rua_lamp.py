"""Opt-in Atlas display control. Only the trusted, single-threaded simulator host can build a view."""
from contextlib import contextmanager
from hashlib import sha256

import numpy as np

PROFILES = ('geometry', 'geometry-native-burner')
CAMERAS = ('agentview', 'robot0_eye_in_hand')
SITE = 'flat_stove_1_burner'
SIZE = 256


def require(ok,reason):
    if not ok:
        raise ValueError(reason)


@contextmanager
def isolated_group(groups,site,visible):
    """Borrow an unused display group only during scene compilation. Restore even on exceptions."""
    require(type(site) is int and 0<=site<len(groups) and len(visible)==6 and not np.any(visible), 'invalid lamp')
    free = next((i for i in range(5,-1,-1) if not np.any(groups==i)),None)
    require(free is not None,'no private display group')
    old = int(groups[site])
    try:
        groups[site] = free
        visible[free] = 1
        require(np.count_nonzero(groups==free)==1,'display group collision')
        yield
    finally:
        groups[site] = old
        visible[free] = 0


def capture(model,data,renderer,camera,profile):
    """Return only an RGB copy. Never force the lamp on, change its alpha or enable all sites."""
    require(camera in CAMERAS and profile in PROFILES,'unknown camera or profile')
    import mujoco as mj
    opt = mj.MjvOption()
    opt.geomgroup[:] = 0
    opt.geomgroup[1] = 1
    opt.sitegroup[:] = 0
    site = int(model.site(SITE).id)
    enabled = profile==PROFILES[1]
    if enabled:
        with isolated_group(model.site_group,site,opt.sitegroup):
            renderer.update_scene(data,camera=camera,scene_option=opt)
    else:
        renderer.update_scene(data,camera=camera,scene_option=opt)
    for obj in renderer.scene.geoms[:renderer.scene.ngeom]:
        if obj.objtype==int(mj.mjtObj.mjOBJ_SITE):
            require(enabled and obj.objid==site, 'foreign site in public image')
    renderer.disable_depth_rendering()
    image = renderer.render().copy()
    validate(image)
    return image


def validate(image):
    require(type(image) is np.ndarray and image.dtype==np.uint8 and image.shape==(SIZE,SIZE,3),'expected Atlas RGB')


def compare(base,lamp,again):
    """One changed pixel counts once, regardless of how many channels changed."""
    for image in (base,lamp,again):
        validate(image)
    require(np.array_equal(base,again),'unaltered rendering is not repeatable')
    rgb = [sha256(image.tobytes()).hexdigest() for image in (base,lamp,again)]
    return dict(rgb=rgb,pixels=int(np.count_nonzero(np.any(base!=lamp,axis=2))))
