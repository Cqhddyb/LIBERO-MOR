"""Decide route availability from a single isolated stereo call per admitted start."""
import argparse
import json
from pathlib import Path
import re

import numpy as np

from dev175 import GATE, SCRIPTS, isolated, verified
from gate175 import (GOALS, HERE, ROOMS, SPLITS, configure, encode, jaw, need, pc, prior, raw, read,
                     save, sensor, sha, trial, verify_files)

TOOL = SCRIPTS/'vla_diag_atlas_tray_tool.py'
PIN = 'ef6ca2a4912cfd48f85ab88d4730bb227a25dc52dd435d26de389815da1da5a4'
REASONS = dict(chocolate_pudding='brown_box',cream_cheese='blue_box',plate='plate',wooden_tray='wooden_tray')
GLOBAL = ('no_plane','plane_disagreement')


def validate(p):
    if set(p)=={'unavailable'}:
        need(p['unavailable'] in GLOBAL,'unexpected cause of no geometry')
        return
    need(set(p)=={'found','missing','plane','orientation'} and type(p['plane']) is float and 0<p['plane']<1.7,
         'unexpected geometry')
    found,missing = p['found'],p['missing']
    need(found.keys()|missing.keys()==REASONS.keys() and found.keys().isdisjoint(missing) and
         all(v==REASONS[k] for k,v in missing.items()),'incomplete or inconsistent detections')
    for k,v in dict(found,orientation=p['orientation']).items():
        need(type(v) is list and len(v)==(4 if k=='orientation' else 2) and
             all(type(x) in (int,float) and -1<=x<=1 for x in v),'invalid coordinate or quaternion')
    need(abs(np.linalg.norm(p['orientation'])-1)<1e-6,'invalid orientation')


def failures(t,missing):
    if type(missing) is str:
        need(missing in GLOBAL,'bad scene-level cause')
        return [missing]
    need(type(missing) is dict and all(k in REASONS and cause==REASONS[k] for k,cause in missing.items()),
         'incorrect reason')
    return [missing[obj] for obj in t.scene.assignments(t.goal)[0] if obj in missing]


def targets(t,p):
    validate(p)
    need(not failures(t,p.get('unavailable',p.get('missing'))),'no oracle fallback')
    a,b = t.scene.assignments(t.goal)[0]
    x,y = (np.array(p['found'][k]) for k in (a,b))
    return list(pc.program(x,y,p['plane'],p['orientation'],b=='wooden_tray'))


def tag(room,i):
    row = verified()[room]['captures'][i]
    return dict(tool=PIN,start=row['start'],views=sha(encode(row['views'])))


def verify(split,doc):
    need(sha(raw(TOOL))==PIN and set(doc)=={'gate','split','rows'} and doc['gate']==GATE and doc['split']==split,
         'not a registered detection panel')
    order = [(room,i) for room in ROOMS for i in SPLITS[split]]
    need(len(doc['rows'])==len(order),'incomplete detections')
    count = 0
    for (room,i),row in zip(order,doc['rows'],strict=True):
        need(set(row)=={'tag','prediction','missing','ns','blocked'} and row['tag']==tag(room,i) and
             re.fullmatch('[a-f0-9]{64}',row['prediction']) and type(row['ns']) is int and row['ns']>0,
             'unbound sensor reading')
        reasons = {g:failures(trial(room,i,g),row['missing']) for g in GOALS}
        need(row['blocked']==reasons,'wrong route-specific abstention')
        count += sum(not v for v in reasons.values())
    return dict(starts=len(order),registered=4*len(order),available=count,blocked=4*len(order)-count)


def measure(root,source,room,i,axis):
    meta = tag(room,i)
    name = f'{room}-{i}'
    save(root/(name+'-lock.json'),meta)
    result,elapsed = isolated(source,room,i,TOOL)
    p = json.loads(result)
    validate(p)
    missing = p.get('unavailable',p.get('missing'))
    if 'orientation' in p:
        wrist = sensor.CAMERAS[1]
        with np.load(source/room/str(i)/(wrist+'.npz'),allow_pickle=False) as f:
            arm = f['eef_xyzw']
        need(sha(arm.tobytes())==verified()[room]['captures'][i]['views'][wrist]['fields']['eef_xyzw'] and
             np.allclose(p['orientation'],jaw.orientation(axis,arm[3:]),rtol=0,atol=1e-9),'jaw transform drift')
    blocked = {}
    for g in GOALS:
        t = trial(room,i,g)
        blocked[g] = failures(t,missing)
        if not blocked[g]:
            commands = np.asarray(targets(t,p))
            need(commands.shape==(14,8) and np.isfinite(commands).all(),'bad command schedule')
    save(root/(name+'.json'),p)
    receipt = dict(tag=meta,prediction=sha(encode(p)),missing=missing,ns=elapsed,blocked=blocked)
    save(root/(name+'-receipt.json'),receipt)
    print(room,i,missing,flush=True)
    return receipt


def run(root,source,split):
    need(sha(raw(TOOL))==PIN,'detection tool drift')
    verify_files(True)
    root.mkdir()
    need(configure(root)==prior()['stack'],'simulation stack changed')
    axis = jaw.verify_robot()
    rows = [measure(root,source,room,i,axis) for room in ROOMS for i in SPLITS[split]]
    doc = dict(gate=GATE,split=split,rows=rows)
    counts = verify(split,doc)
    save(root/'detections.json',doc)
    print(counts)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--dev',type=Path,required=True)
    a = parser.parse_args()
    run(a.dev.resolve(),a.source.resolve(strict=True),'dev')
