"""Two flat packages and two receivers. Public RGB-D and wrist readings only.

Return independent per-object estimates: an absent tray is not an absent plate.
This hand-built category tool is not a VLA or a general object detector.
"""
import json
import math
import sys

import numpy as np

from vla_diag_atlas_stereo_tool import (DetectionError, boxes, check, cloud, cv2, decode, fuse,
                                         plane, receiver, regions, unique)


def tray_floor(external,points,level):
    """An unclipped, approximately rectangular low board visible between the high sides."""
    def candidates():
        for lo,hi,_,_,clipped in regions(external,points,level,(.003,.026),500):
            short,long = sorted(hi-lo)
            if not clipped and .130<=short<=.165 and .195<=long<=.245:
                yield ((lo+hi)*.5).tolist(),None
    return unique(candidates(),'wooden_tray')


def locate(external,wrist):
    views = [external,wrist]
    xyz = list(map(cloud,views))
    level = plane(xyz[0])
    if abs(plane(xyz[1])-level)>.003:
        raise DetectionError('plane_disagreement')
    groups = [list(boxes(v,p,level)) for v,p in zip(views,xyz,strict=True)]
    measured = np.roll(wrist['eef_xyzw'][3:],1)
    angles = (math.pi/2,math.pi)
    orientation = max(([0.,math.cos(a),math.sin(a),0.] for a in angles),key=lambda q:abs(np.dot(q,measured)))
    detectors = dict(chocolate_pudding=lambda:fuse(groups,views,level,1,'brown_box'),
                     cream_cheese=lambda:fuse(groups,views,level,-1,'blue_box'),
                     plate=lambda:receiver(external,xyz[0],level,(.003,.026),.097,.147,500,'plate'),
                     wooden_tray=lambda:tray_floor(external,xyz[0],level))
    found,missing = {},{}
    for name,detect in detectors.items():
        try:
            found[name] = detect()
        except DetectionError as error:
            missing[name] = str(error)
    return dict(found=found,missing=missing,plane=level,orientation=orientation)


if __name__=='__main__':
    cv2.setNumThreads(1)
    check(len(sys.argv)==1 and not {'mujoco','libero','robosuite','policy_smoke'}&sys.modules.keys(),'data only')
    try:
        result = locate(*decode(sys.stdin.buffer.read(2_000_001)))
    except DetectionError as error:
        result = dict(unavailable=str(error))
    print(json.dumps(result,allow_nan=False,separators=(',',':')))
