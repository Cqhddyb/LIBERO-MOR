"""Development RGB-D tool for two flat packages, a plate and a tall basket.

Reads only the two calibrated views on stdin, never a task, simulator, answer,
filename, seed, object pose or request ID. This is a hand-designed tool, not a VLA.
"""
from __future__ import annotations

import io
import json
import math
import sys

import cv2
import numpy as np

from vla_diag_atlas_rgbd import FIELDS, check, cloud


class DetectionError(ValueError):
    pass


def candidates(view, points, level, band, spans, min_pixels):
    """Reject small, partial or dimensionally implausible connected components."""
    height=points[:,:,2]-level
    mask=(height>=band[0]) & (height<=band[1])
    n,labels,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8),connectivity=8)
    for j in range(1,n):
        x,y,w,h,count=stats[j]
        if count<min_pixels or x==0 or y==0 or x+w==mask.shape[1] or y+h==mask.shape[0]:
            continue
        component=labels==j
        lo,hi=np.percentile(points[component,:2],[2,98],axis=0)
        if not all(a<=v<=b for v,(a,b) in zip(hi-lo,spans,strict=True)):
            continue
        rgb=view['color'][component].mean(axis=0)
        yield ((lo+hi)*.5).tolist(), float(rgb[0]-rgb[2])


def plane(points):
    z=points[:,:,2]
    # A dense horizontal surface must explain at least 1/5 of the image.
    levels,counts=np.unique(np.rint(1000*z),return_counts=True)
    if counts.max()<.2*z.size:
        raise DetectionError('no_plane')
    return float(levels[np.argmax(counts)]*.001)


def unique(rows, name):
    items=list(rows)
    if len(items)!=1: raise DetectionError(name)
    return items[0][0]


def locate(external,wrist):
    ext,hand=cloud(external),cloud(wrist)
    level=plane(ext)
    if abs(level-plane(hand))>.003: raise DetectionError('plane_disagreement')
    boxes=list(candidates(wrist,hand,level,(.003,.040),((.055,.105),(.026,.062)),120))
    brown=unique((r for r in boxes if r[1]>6),'brown_box')
    blue=unique((r for r in boxes if r[1]<-6),'blue_box')
    plate=unique(candidates(external,ext,level,(.003,.026),((.097,.147),(.097,.147)),500),'plate')
    basket=unique(candidates(external,ext,level,(.110,.175),((.125,.20),(.125,.20)),350),'basket')
    # In the Panda hand frame the jaws travel along local X. Both vertical rolls
    # close along world Y. Use the one closer to the measured wrist orientation.
    measured=wrist['eef_xyzw'][3:]
    c=math.sqrt(.5)
    rot=max(([0.,c,c,0.],[0.,-c,c,0.]),key=lambda q:abs(np.dot(q[1:]+q[:1],measured)))
    return dict(chocolate_pudding=brown,cream_cheese=blue,plate=plate,basket=basket,
                plane=level,orientation=rot)


def decode(data):
    check(0<len(data)<=2_000_000,'payload size')
    with np.load(io.BytesIO(data),allow_pickle=False) as bundle:
        names=[f'{v}_{k}' for v in ('external','wrist') for k in FIELDS]
        check(sorted(bundle.files)==sorted(names),'only sensor arrays are permitted')
        return [{k:bundle[f'{v}_{k}'] for k in FIELDS} for v in ('external','wrist')]


def main():
    cv2.setNumThreads(1)
    if len(sys.argv)!=1 or {'mujoco','robosuite','libero','policy_smoke'}.intersection(sys.modules):
        raise RuntimeError('not isolated')
    views=decode(sys.stdin.buffer.read(2_000_001))
    try:
        result={'locations':locate(*views)}
    except DetectionError as exc:
        result={'missing':str(exc)}
    print(json.dumps(result,allow_nan=False,separators=(',',':')))


if __name__=='__main__': main()
