"""Development sensor process: return dimensions only, never absolute locations."""
import json
import sys

from vla_diag_atlas_stereo_tool import DetectionError, check, cloud, cv2, decode, plane, regions


def shape(view):
    points = cloud(view)
    try:
        level = plane(points)
    except DetectionError:
        return None
    return {str(band):[[*sorted(round(float(v)*1000) for v in hi-lo),round(top*1000),clipped]
                       for lo,hi,_,top,clipped in regions(view,points,level,band,120)]
            for band in ((.003,.095),(.004,.06),(.01,.04),(.003,.026))}


if __name__=='__main__':
    cv2.setNumThreads(1)
    check(len(sys.argv)==1 and not {'mujoco','libero','robosuite','policy_smoke'}&sys.modules.keys(),'data only')
    print(json.dumps([shape(v) for v in decode(sys.stdin.buffer.read(2_000_001))],allow_nan=False))
