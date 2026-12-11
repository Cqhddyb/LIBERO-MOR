"""Model-boundary helpers, independent of LIBERO environment implementation."""
from __future__ import annotations

import numpy as np


def axis_angle(quaternion):
    quat = np.asarray(quaternion, dtype=np.float32).copy()
    if quat.shape != (4,):
        raise ValueError(f"Expected xyzw quaternion, got {quat.shape}")
    quat[3] = np.clip(quat[3], -1, 1)
    denominator = np.sqrt(1 - quat[3] ** 2)
    if denominator < 1e-10:
        return np.zeros(3, dtype=np.float32)
    return (quat[:3] * (2 * np.arccos(quat[3]) / denominator)).astype(np.float32)


def state8(state):
    value = np.concatenate((state["robot0_eef_pos"],
                            axis_angle(state["robot0_eef_quat"]),
                            state["robot0_gripper_qpos"])).astype(np.float32)
    if value.shape != (8,) or not np.isfinite(value).all():
        raise ValueError("Invalid LIBERO position/axis-angle/gripper state")
    return value


def action7(action):
    value = np.asarray(action, dtype=np.float32)
    if value.shape != (7,) or not np.isfinite(value).all():
        raise ValueError(f"Invalid policy action: {value}")
    return value


def oxe_gripper(action):
    value = action7(action).copy()
    # OXE LIBERO adapters encode open=1, close=0; MuJoCo LIBERO expects
    # open=-1, close=+1. Thresholding avoids an accidental zero command.
    value[-1] = -1.0 if value[-1] > 0.5 else 1.0
    return value
