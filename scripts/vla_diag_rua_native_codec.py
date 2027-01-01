"""Convert typed policy inputs, not raw simulator dictionaries or JSON headers.

Only for Atlas RUA (top row first) <-> the vla_diag native LIBERO wire
(OpenGL bottom row first). Do not apply to an already converted observation.
Both directions preserve the model-facing float32 state and RGB channel order.
"""
import numpy as np

RUA = 'atlas-rua-top-first'
NATIVE = 'libero-opengl-bottom-first'
VIEWS = ('agentview_image','robot0_eye_in_hand_image')
STATE = {'robot0_eef_pos':3,'robot0_eef_quat':4,'robot0_gripper_qpos':2}


def convert(obs, *, source, target):
    """Return an independent six-field copy. Never guess layout from image content."""
    if (source,target) not in ((RUA,NATIVE),(NATIVE,RUA)):
        raise ValueError('declare two different supported row conventions')
    if set(obs) != {'instruction',*VIEWS,*STATE}:
        raise ValueError('expected only six public fields')
    text = obs['instruction']
    if type(text) is not str or not text.strip() or len(text.encode('utf8')) > 2048:
        raise ValueError('bad instruction')
    out = dict(instruction=text)
    for k in VIEWS:
        x = obs[k]
        if type(x) is not np.ndarray or x.dtype != np.uint8 or x.shape != (256,256,3):
            raise ValueError('expected RGB uint8[256,256,3]')
        out[k] = x[::-1].copy(order='C')
    for k, n in STATE.items():
        x = obs[k]
        if type(x) is not np.ndarray or x.shape != (n,) or x.dtype != np.float32 or not np.isfinite(x).all():
            raise ValueError('expected finite model-facing float32 state')
        out[k] = x.copy()
    if not .999 <= np.linalg.norm(out['robot0_eef_quat']) <= 1.001:
        raise ValueError('invalid quaternion')
    return out


def actions(block, *, horizon):
    """Validate native normalized XYZ/rotation/gripper, with no sign change or binning."""
    if (type(horizon) is not int or not 1 <= horizon <= 20 or type(block) is not np.ndarray
            or block.dtype != np.float32 or block.shape != (horizon,7)
            or not np.isfinite(block).all() or np.max(np.abs(block)) > 1):
        raise ValueError('expected normalized float32[H,7] with 1 <= H <= 20')
    return block.copy(order='C')
