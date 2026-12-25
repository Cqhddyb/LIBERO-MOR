"""AT08d. Small, disjoint overlays for a host with the matching Python / CUDA stack."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path, PurePosixPath
import sys

import stage_runtime as rt

SIM = 'sim2/sim6/'
DIST = 'py/lib/python3.10/site-packages/'
POLICY = ('lerobot-0.4.4','peft-0.21.3','accelerate-1.15.0','diffusers-0.35.2',
          'huggingface_hub-0.35.3','jsonlines-4.0.0','termcolor-3.3.0')
SCENE = ('scenes/libero_tabletop_base_style.xml', 'textures/light-gray-floor-tile.png',
         'textures/light-gray-plaster.png','textures/martin_novak_wood_table.png',
         'textures/tile_grigia_caldera_porcelain_floor.png','textures/smooth_light_gray_plaster.png',
         'stable_hope_objects/chocolate_pudding','stable_hope_objects/cream_cheese',
         'stable_scanned_objects/plate','stable_scanned_objects/basket','turbosquid_objects/white_yellow_mug')
SUITE_MESH = ('robots/panda/', 'grippers/meshes/panda_gripper/', 'grippers/panda_gripper.xml',
              'mounts/', 'textures/')
GROUPS = {
    'adapter': tuple(DIST+name for pkg in POLICY for name in (pkg.split('-')[0],pkg+'.dist-info')),
    'processor': tuple(DIST+x for x in ('num2words','num2words-0.5.14.dist-info','docopt.py','docopt-0.6.2.dist-info')),
    'table': tuple(rt.ASSETS+x for x in SCENE),
    'physics': ('sim2/gl6',SIM[:-1]),
    'jit': (SIM[:-1],), 'math': (SIM[:-1],), 'vision': (SIM[:-1],), 'plot': (SIM[:-1],),
}


def owner(name):
    if name.startswith(DIST):
        return 'processor' if name.startswith(GROUPS['processor']) else 'adapter'
    if name.startswith(rt.ASSETS):
        return 'table'
    if name.startswith('sim2/gl6/'):
        return 'physics'
    if not name.startswith(SIM):
        return None
    rel = name.removeprefix(SIM)
    pkg = rel.split('/')[0].split('-')[0]
    if rel.startswith('robosuite/models/assets/'):
        asset = rel.removeprefix('robosuite/models/assets/')
        if asset != 'base.xml' and not asset.startswith(SUITE_MESH):
            return None
    if pkg in ('numba','llvmlite'):
        return 'jit'
    if pkg in ('numpy','numpy.libs','scipy','scipy.libs'):
        return 'math'
    if pkg in ('cv2','opencv_python','opencv_python.libs'):
        return 'vision'
    if pkg in ('PIL','pillow','pillow.libs','matplotlib','fontTools','fonttools','kiwisolver',
               'skimage','scikit_image','networkx','mpl_toolkits','contourpy','tifffile','imageio'):
        return 'plot'
    return 'physics'


def allowed(group, name, base):
    if group not in GROUPS or not base(group,name) or owner(name) != group:
        return False
    path = PurePosixPath(name)
    return not ({'test','tests','testing_data','examples','demos','test_data','testdata'} & set(path.parts))


@contextmanager
def overlay():
    # Scope all filters to the single-process pack/receive call, including disk revalidation.
    original, roots = rt.permitted, rt.ROOTS
    rt.ROOTS = GROUPS
    rt.permitted = lambda group,name: allowed(group,name,original)
    try:
        yield
    finally:
        rt.permitted, rt.ROOTS = original, roots


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['list','pack','receive','verify'])
    ap.add_argument('root',type=Path)
    ap.add_argument('group',choices=GROUPS,nargs='?')
    a = ap.parse_args()
    os.umask(0o077)
    with overlay():
        if a.action == 'list':
            union = set()
            for g in GROUPS:
                names = list(rt.files(a.root,g))
                rt.require(names and len(names)==len(set(names)) and union.isdisjoint(names),'role collision')
                union.update(names)
                print(g,len(names),sum((a.root/n).lstat().st_size for n in names))
        elif a.action == 'pack':
            print(json.dumps(rt.package(a.root.resolve(),a.group,sys.stdout.buffer)),file=sys.stderr)
        elif a.action == 'receive':
            print(json.dumps(rt.receive(a.root,a.group,sys.stdin.buffer)))
        else:
            result=rt.package(a.root.resolve(),a.group,None)
            rt.require(rt.line(result)==(a.root/'verified.json').read_bytes(), 'role not verified')
            print(json.dumps(result))
