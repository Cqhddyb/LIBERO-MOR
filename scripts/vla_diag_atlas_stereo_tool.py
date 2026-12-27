"""Data-only two-view tool for the two flat packages. No task, layout or simulator input.

This is a category-specific visual skill, not a general detector. Assumptions:
flat board, axis-aligned packages of similar size, brown vs blue printing.
"""
from __future__ import annotations

import json
import math
import sys

import cv2
import numpy as np
from vla_diag_atlas_table_tool import DetectionError, check, cloud, decode, plane, unique


def regions(view, points, level, band, minimum):
    h = points[:, :, 2]-level
    mask = ((h >= band[0]) & (h <= band[1])).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    for j in range(1, n):
        x, y, w, height, count = stats[j]
        if count < minimum:
            continue
        selected = labels == j
        lo, hi = np.percentile(points[selected, :2], [2, 98], axis=0)
        rgb = view['color'][selected].mean(axis=0)
        clipped = x == 0 or y == 0 or x+w == mask.shape[1] or y+height == mask.shape[0]
        yield lo, hi, float(rgb[0]-rgb[2]), float(np.percentile(h[selected], 90)), bool(clipped)


def occluded(view, xyz):
    """Is the hypothesized missing edge behind a nearer surface or outside the frame?"""
    T = view['T']
    ray = (xyz-T[:3, 3]) @ T[:3, :3]
    if ray[2] <= 0:
        return True
    u, v = np.rint((view['K'] @ ray)[:2]/ray[2]).astype(int)
    height, width = view['depth'].shape
    return not (0 <= u < width and 0 <= v < height) or view['depth'][v, u] < ray[2]-.012


def boxes(view, points, level):
    for lo, hi, color, top, _ in regions(view, points, level, (.003, .045), 60):
        length, width = hi-lo
        if (.013 <= length <= .105 and .012 <= width <= .062 and
                .026 <= top <= .044 and abs(color) > 6):
            yield lo, hi, color, top


def fuse(rows, views, level, sign, name):
    # Anchor on the view showing most of the long side, not on a gripper-side crop.
    groups = [[r for r in group if sign*r[2] > 6] for group in rows]
    anchors = [(j, r) for j, group in enumerate(groups) for r in group if r[1][0]-r[0][0] >= .055]
    if not anchors:
        raise DetectionError(name)
    j, (lo, hi, _, top) = max(anchors, key=lambda x: np.prod(x[1][1]-x[1][0]))
    if sum(k == j for k, _ in anchors) != 1:
        raise DetectionError(name)
    # Correspondence requires compatible height and an overlapping footprint.
    matches = [(a,b) for a,b,_,h in groups[1-j] if abs(h-top) <= .009 and
               np.all(np.minimum(hi,b)-np.maximum(lo,a) >= -.003)]
    if len(matches) > 1 or (not matches and any(k != j for k,_ in anchors)):
        raise DetectionError(name)
    if matches:
        a,b = matches[0]
        lo,hi = np.minimum(lo,a), np.maximum(hi,b)
    if np.any(hi-lo > [.105,.062]):
        raise DetectionError(name)
    center = (lo+hi)*.5
    # Estimate a truncated side only when neither camera could see the missing part.
    for k, typical in enumerate((.080, .044)):
        gap = typical-(hi[k]-lo[k])
        if gap <= .006:
            continue
        blocked = []
        for edge, direction in ((lo, -1), (hi, 1)):
            point = np.array([*center, level+top])
            point[k] = edge[k]+direction*gap*.65
            blocked.append(all(occluded(view, point) for view in views))
        if blocked[0] != blocked[1]:
            center[k] += (-1 if blocked[0] else 1)*gap*.5
    return center.tolist()


def receiver(view, points, level, band, low, high, minimum, name):
    def choices():
        for lo,hi,_,_,_ in regions(view,points,level,band,minimum):
            if np.all((hi-lo >= low) & (hi-lo <= high)):
                yield ((hi+lo)*.5).tolist(), None
    return unique(choices(),name)


def locate(external, wrist):
    views = [external, wrist]
    xyz = list(map(cloud, views))
    level = plane(xyz[0])
    if abs(plane(xyz[1])-level) > .003:
        raise DetectionError('plane_disagreement')
    groups = [list(boxes(v,p,level)) for v,p in zip(views,xyz,strict=True)]
    brown = fuse(groups, views, level, 1, 'brown_box')
    blue = fuse(groups, views, level, -1, 'blue_box')
    plate = receiver(external,xyz[0],level,(.003,.026),.097,.147,500,'plate')
    basket = receiver(external,xyz[0],level,(.110,.175),.125,.20,350,'basket')
    # Same AT09d-r1 static jaw transform; the host checks its XML and this value.
    measured = np.roll(wrist['eef_xyzw'][3:],1)
    options = ([0.,math.cos(a),math.sin(a),0.] for a in (math.pi/2,math.pi))
    orientation = max(options,key=lambda q:abs(np.dot(q,measured)))
    return dict(chocolate_pudding=brown, cream_cheese=blue, plate=plate, basket=basket,
                plane=level, orientation=orientation)


def main():
    cv2.setNumThreads(1)
    check(len(sys.argv) == 1 and not {'mujoco','libero','robosuite','policy_smoke'}.intersection(sys.modules),
          'isolated sensor inputs only')
    views = decode(sys.stdin.buffer.read(2_000_001))
    try:
        result = dict(locations=locate(*views))
    except DetectionError as error:
        result = dict(missing=str(error))
    print(json.dumps(result, allow_nan=False, separators=(',',':')))


if __name__ == '__main__':
    main()
