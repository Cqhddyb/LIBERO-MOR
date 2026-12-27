"""Independent software RGB-D admission for the two package / wooden tray workspaces."""
import argparse
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-129-rua-living-skills'))
from gate129 import (ASSETS, GOALS, ROOT, admission, bank, capture, configure, encode, jaw, need, pc,
                     prior, raw, read, save, sensor, sha, v, verify_files)

ROOMS = ('kitchen','study')
SPLITS = {'dev':(0,),'transfer':(1,2,3,4)}
SCENES = {k:bank.SCENES[k+'--chocolate_pudding--cream_cheese'] for k in ROOMS}
VERSION = 'rua-tray-admission-175-v1'


def trial(room,i,g):
    need(room in ROOMS and type(i) is int and i in range(5) and g in GOALS,'unknown control')
    t = pc.smoke.Trial(SCENES[room].id,i,g)
    need(t.scene.objects[:4]==('chocolate_pudding','cream_cheese','plate','wooden_tray'),'unexpected vocabulary')
    return t


def proof(room,cpu):
    need(len(cpu)==5,'incomplete room')
    scene = SCENES[room]
    for i,pair in enumerate(cpu):
        need(not admission.cpu_reasons(scene,i,pair),'unverified physical start')
    return dict(scene_id=scene.id,cpu=cpu,summary=dict(matched=len(cpu)))


def views_ok(views):
    need(set(views)==set(sensor.CAMERAS),'camera roster')
    for row in views.values():
        need(set(row)=={'fields','roundtrip_px','valid_depth'} and 0<=row['roundtrip_px']<1e-5 and
             row['valid_depth']==65536 and set(row['fields'])==set(sensor.FIELDS) and
             all(re.fullmatch('[0-9a-f]{64}',s) for s in row['fields'].values()),'incomplete camera')
    a,b = [views[n]['fields'] for n in sensor.CAMERAS]
    need(a['T']!=b['T'] and a['color']!=b['color'] and all(a[k]==b[k] for k in ('eef_xyzw','fingers')),
         'inconsistent calibration or proprioception')


def report(rooms):
    verify_files()
    need(set(rooms)==set(ROOMS),'workspace roster')
    starts,images = set(),set()
    for room,doc in rooms.items():
        ref = proof(room,doc['cpu'])
        need(set(doc)==set(ref)|{'captures'} and len(doc['captures'])==5 and
             all(doc[k]==x for k,x in ref.items()),'wrong room')
        for i,row in enumerate(doc['captures']):
            views = row['views']
            views_ok(views)
            need(set(row)=={'init','views','second','capture_ns','start'} and row['init']==i and
                 row['start']==trial(room,i,'ap').scene.start(i)['start_id'] and
                 row['second']==sha(encode(views)) and len(row['capture_ns'])==2 and
                 all(type(ns) is int and ns>0 for ns in row['capture_ns']),'unpaired or untimed capture')
            starts.add(row['start'])
            images.add(views[sensor.CAMERAS[0]]['fields']['color'])
    need(len(starts)==len(images)==10,'reused view or start')
    return dict(schema=VERSION,assets=ASSETS,robot=jaw.XML,rooms=rooms,
                summary=dict(starts=10,paired_tasks=20,sensor_reads=80,tool_calls=0,policy_calls=0,physical_controls=0))


def checked(path,pin=None):
    doc = read(path,pin)
    need(encode(doc)==encode(report(doc['rooms'])),'gate drift')
    return doc


def run(root):
    verify_files(True)
    root.mkdir()
    need(configure(root)==prior()['stack'],'stack mismatch')
    sensor.software_device()
    jaw.verify_robot()
    rooms = {}
    for room,scene in SCENES.items():
        folder = root/room
        folder.mkdir()
        cpu = [admission.measure_cpu(scene,i,folder/'cpu'/str(i)) for i in range(5)]
        save(folder/'cpu.json',cpu)
        doc = proof(room,cpu)
        rows = []
        for i in range(5):
            path = folder/str(i)
            t = time.monotonic_ns()
            views = capture(path,trial(room,i,'ap'),doc,store=True)
            mid = time.monotonic_ns()
            other = capture(path/'other',trial(room,i,'br'),doc,store=False)
            times = [mid-t,time.monotonic_ns()-mid]
            need(encode(views)==encode(other),'goal leaked into views')
            views_ok(views)
            row = dict(init=i,start=scene.start(i)['start_id'],views=views,second=sha(encode(other)),capture_ns=times)
            save(path/'capture.json',row)
            rows.append(row)
            print('VERIFIED',room,i,flush=True)
        rooms[room] = dict(**doc,captures=rows)
    save(root/'gate.json',report(rooms))
    return checked(root/'gate.json')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--run',type=Path)
    group.add_argument('--verify',type=Path)
    a = parser.parse_args()
    print((run(a.run.resolve()) if a.run else checked(a.verify))['summary'])
