"""Opt-in second-stage category detector, returning only a thin blue package or abstention."""
import json
import sys

from vla_diag_atlas_stereo_tool import DetectionError, check, cloud, cv2, decode, fuse, plane, regions


def thin(view,points,level):
    # Match the original box geometry and bands. Only the top-height interval is different.
    for lo,hi,color,top,_ in regions(view,points,level,(.003,.045),60):
        length,width = hi-lo
        if .013<=length<=.105 and .012<=width<=.062 and .014<=top<.026 and color < -6:
            yield lo,hi,color,top


def locate(views):
    xyz = list(map(cloud,views))
    level = plane(xyz[0])
    check(abs(plane(xyz[1])-level)<=.003,'inconsistent plane')
    rows = [list(thin(v,p,level)) for v,p in zip(views,xyz,strict=True)]
    return fuse(rows,views,level,-1,'blue_box')


if __name__=='__main__':
    cv2.setNumThreads(1)
    check(len(sys.argv)==1 and not {'mujoco','libero','robosuite','policy_smoke'}&sys.modules.keys(),'data only')
    try:
        result = dict(cream_cheese=locate(decode(sys.stdin.buffer.read(2_000_001))))
    except DetectionError as error:
        check(str(error)=='blue_box','inconsistent first stage')
        result = dict(missing='blue_box')
    print(json.dumps(result,allow_nan=False))
