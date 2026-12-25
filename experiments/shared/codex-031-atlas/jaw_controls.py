"""AT09d-r1. Change only the jaw coordinate transform of the public visual tool."""
from __future__ import annotations

import argparse
from copy import deepcopy
import importlib.util
import json
import math
import os
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

from bank_audit import HERE, encode, need, sha
from native_reset import configure, save
from reset_census import prior
import pose_controls as pc
import visual_controls as v

PROTOCOL='AT09d-r1-public-jaw-frame-v1'
V1='883ebd54d25151c17f2004195373516b8f111915ea858583d3170eb2b9ef2f06'
XML='066fd7ae45afb11e1844869360e587646e9768210ba5389aa3cd35292cde29c1'


def key(t):
    return t.key(policy=PROTOCOL,adapter=v.TOOL_PIN,budget=pc.N,reset_seed=0)


def axis(raw):
    """Static mount kinematics, independent of every scene and simulation state."""
    from scipy.spatial.transform import Rotation
    def vector(body,field): return np.fromstring(body.attrib[field],sep=' ')
    def rotation(body): return Rotation.from_quat(np.roll(vector(body,'quat'),-1))
    palm=ET.fromstring(raw).find('./worldbody/body[@name="right_gripper"]')
    axes=[]
    for side in ('leftfinger','rightfinger'):
        leaf=palm.find(f'./body[@name="{side}"]')
        joint=leaf.find('joint')
        need(joint.attrib['type']=='slide','nonlinear joint')
        axes.append((rotation(palm)*rotation(leaf)).apply(vector(joint,'axis')))
    need(np.allclose(axes,[[0.,1.,0.]]*2,rtol=0,atol=1e-9),'unverified alternative axis')
    return axes[0]


def verify_robot():
    folder=Path(importlib.util.find_spec('robosuite').origin).parent
    raw=(folder/'models/assets/grippers/panda_gripper.xml').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==XML,'different robot')
    return axis(raw)


def orientation(direction,xyzw):
    angle=.5*math.atan2(direction[1],direction[0])+math.pi/4
    options=([0.,math.cos(a),math.sin(a),0.] for a in (angle,angle+math.pi/2))
    return max(options,key=lambda q:abs(np.dot(q,np.roll(xyzw,1))))


def base():
    raw=(HERE/'visual_controls.json').read_bytes().replace(b'\r\n',b'\n')
    need(sha(raw)==V1,'unexpected predecessor')
    old=json.loads(raw)
    need(v.report(old['estimates'],old['rows'])==old and old['summary']['cpu_replays']==20,'bad prior panel')
    return old


def fixed(old,entry,source,frames,direction):
    i=entry['init']
    p=json.loads((source/f'vision{i}.json').read_bytes())
    need(sha(encode(p))==old['estimates'][i]['prediction_pin'],'unlocked prediction')
    v.validate(p)
    # Only read the measured wrist pose from the public channel, never image content here.
    cam='robot0_eye_in_hand'
    with np.load(frames/str(i)/(cam+'.npz'),allow_pickle=False) as f:
        arm=f['eef_xyzw']
    need(sha(arm.tobytes())==entry['views'][cam]['fields']['eef_xyzw'],'unlocked proprioception')
    updated=deepcopy(p)
    updated['locations']['orientation']=orientation(direction,arm[3:])
    for g in ('ap','ar','bp','br'):
        a,b=np.array(v.targets(p,g)),np.array(v.targets(updated,g))
        need(a.shape==b.shape==(14,8) and np.array_equal(a[:,[0,1,2,7]],b[:,[0,1,2,7]])
             and np.allclose(abs(np.sum(a[:,3:7]*b[:,3:7],axis=1)),math.sqrt(.5)), 'not a pure quarter turn')
    return updated


def report(records,rows):
    old=base()
    need(len(rows)==20 and len(records)==5,'incomplete correction')
    for i,r in enumerate(records):
        expected=old['estimates'][i]['prediction_pin']
        need(set(r)=={'init','v1_pin','corrected_pin'} and r['init']==i and r['v1_pin']==expected and
             re.fullmatch('[0-9a-f]{64}',r['corrected_pin']) and r['corrected_pin']!=expected,'unverified estimate')
    changes={}
    for (i,g),r,prev in zip(pc.PLAN,rows,old['rows'],strict=True):
        pc.check_row(i,g,r,key)
        need(r['key']!=prev['key'] and r['physical']['commands']!=prev['physical']['commands'],'duplicate control')
        a,b=pc.scores(prev),pc.scores(r)
        for metric in ('grasp','lifted','carried','strict','tolerant','supported'):
            counter=changes.setdefault(metric,{'both':0,'gain':0,'loss':0,'neither':0})
            counter[('neither','gain','loss','both')[2*int(a[metric])+int(b[metric])]]+=1
    summary=dict(vision_calls=0,reused_predictions=5,policy_calls=0,action_receipts=sum(len(r['receipts']) for r in rows),
                 cpu_replays=len(rows),all=v.group(rows),tool_dev=v.group(rows[4:8]),
                 other_starts=v.group(rows[:4]+rows[8:]),versus_v1=changes)
    return dict(protocol=PROTOCOL,privileged=False,selection='forced',robot_xml=XML,prior=V1,
                estimates=records,rows=rows,summary=summary)


def run(root,source,frames):
    root.mkdir(parents=True)
    need(configure(root)==prior()['stack'],'bad simulator')
    direction=verify_robot()
    old=base()
    ids=[key(pc.request(*p)) for p in pc.PLAN]
    need(len(set(ids))==20 and not set(ids)&{r['key'] for r in old['rows']},'request collision')
    save(root/'plan.json',ids)
    estimates=[];rows=[]
    for i,entry in enumerate(v.load_receipt()):
        prediction=fixed(old,entry,source,frames,direction)
        save(root/f'vision{i}.json',prediction)
        estimates.append(dict(init=i,v1_pin=old['estimates'][i]['prediction_pin'],corrected_pin=sha(encode(prediction))))
        for k in range(4*i,4*i+4):
            rows.append(pc.run_one(root,k,targets=v.targets(prediction,pc.PLAN[k][1]),make_key=key,runner=__file__))
    result=report(estimates,rows)
    save(root/'jaw_controls.json',result)
    print('Complete audit',result['summary']['cpu_replays'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    for k in ('run','replay','verify'): mode.add_argument('--'+k,type=Path)
    parser.add_argument('--frames',type=Path)
    parser.add_argument('--source',type=Path)
    parser.add_argument('--index',type=int,choices=range(20))
    args=parser.parse_args()
    if args.verify:
        raw=args.verify.read_bytes().replace(b'\r\n',b'\n')
        doc=json.loads(raw)
        result=report(doc['estimates'],doc['rows'])
        need(encode(result)+b'\n'==raw,'report drift')
        print(sha(raw),result['summary'])
    elif args.replay:
        need(os.environ.get('CUDA_VISIBLE_DEVICES')=='' and args.index is not None,'CPU only replay')
        pc.run_one(args.replay,args.index,True,make_key=key,runner=__file__)
    else:
        need(args.frames is not None and args.source is not None and os.environ.get('CUDA_VISIBLE_DEVICES')=='','CPU and fixtures required')
        run(args.run.resolve(),args.source.resolve(strict=True),args.frames.resolve(strict=True))
