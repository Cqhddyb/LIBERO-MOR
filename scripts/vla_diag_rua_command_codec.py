"""Transport sensitivity control, not a change to the production continuous OSC interface."""
from __future__ import annotations

import numpy as np

SCALES = {'f32':None,'q127':127,'q7':7}


def transport(u,mode):
    if (mode not in SCALES or not isinstance(u,np.ndarray) or u.dtype!=np.float32
            or u.ndim not in (1,2) or u.shape[-1]!=7 or not u.size or not np.isfinite(u).all()
            or (np.abs(u)>1).any()):
        raise ValueError('expected normalized seven-channel float32 commands')
    out = u.copy()
    scale = SCALES[mode]
    if scale is not None:
        z = np.rint(u[...,:6].astype(np.float64)*scale).astype(np.int8)
        out[...,:6] = z.astype(np.float64)/scale
    return out


def residual(raw,sent,mode):
    """Measure transmission error only, never a difference between two closed-loop policies."""
    if raw.ndim!=2 or sent.dtype!=np.float32 or sent.shape!=raw.shape or transport(raw,mode).tobytes()!=sent.tobytes():
        raise ValueError('wrong command mapping')
    delta = np.abs(sent[:,:6].astype(np.float64)-raw[:,:6])
    ticks = np.flatnonzero(np.any(delta>0,axis=1))
    return dict(changed_ticks=len(ticks),first=int(ticks[0]+1) if len(ticks) else None,
                changed_values=int(np.count_nonzero(delta)),max_abs=float(delta.max()),squared=float((delta**2).sum()))
