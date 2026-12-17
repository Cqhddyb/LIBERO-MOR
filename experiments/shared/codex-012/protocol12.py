"""Protocol and action measurements. Importing this module needs only Python."""
import hashlib

STEPS = (36, 110, 130)
FIELDS = ('agentview_image', 'robot0_eye_in_hand_image', 'robot0_eef_pos',
          'robot0_eef_quat', 'robot0_gripper_qpos')
LAGS = {'external': (0,), 'wrist': (1,), 'pose': (2, 3), 'gripper': (4,)}
BIASES = {'plus': .020, 'minus': -.020}
BRANCHES = ('clean', *LAGS, *BIASES, 'repeat')
EPS = 1e-6


def groups(stage):
    if stage == 'dev':
        return [(0, 0)]
    assert stage == 'diagnostic'
    return [(i, j) for i in range(3, 7) for j in range(3)]


def intervene(now, old, branch):
    assert branch in BRANCHES
    data = {k: (old if i in LAGS.get(branch, ()) else now)[k].copy()
            for i, k in enumerate(FIELDS)}
    if branch in BIASES:
        data[FIELDS[2]][0] += BIASES[branch]
    return data


def block_metrics(a, base):
    import numpy as np
    assert a.shape == base.shape == (8, 7) and a.dtype == base.dtype == np.float32
    assert np.isfinite(a).all() and np.abs(a).max() <= 1.000001
    diff = a.astype(np.float64) - base
    return dict(sha=hashlib.sha256(a.tobytes()).hexdigest(),
                max_abs=float(np.abs(diff).max()),
                translation=float(np.linalg.norm(diff[:, :3], axis=1).mean()),
                rotation=float(np.linalg.norm(diff[:, 3:6], axis=1).mean()),
                grip=float(np.abs(diff[:, 6]).mean()),
                switches=int(((a[:, 6] > 0) != (base[:, 6] > 0)).sum()),
                mean_x=float(a[:, 0].mean(dtype=np.float64)))
