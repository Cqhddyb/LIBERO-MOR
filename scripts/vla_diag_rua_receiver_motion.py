"""Receiver-aware diagnostics for a manipulation window. Standard library; no model or simulator imports."""
from hashlib import sha256
import json
import math
import re

VERSION = 'receiver-motion-after-return-v1'
BODIES = ('a','b','tray','basket')


def need(test,why):
    if not test:
        raise ValueError(why)


def pin(data):
    return sha256(json.dumps(data,allow_nan=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def distances(start,point):
    need(len(start)==len(point)==3 and all(type(x) in (int,float) and math.isfinite(x)
         for p in (start,point) for x in p),'invalid world xyz in metres')
    x,y,z = (b-a for a,b in zip(start,point,strict=True))
    return math.hypot(x,y),z,math.hypot(x,y,z)


def reduce_motion(points,final):
    """points = one boundary sample then N post-step samples. Never commit absolute positions."""
    need(len(points)>=4,'missing anchor or window')
    measured = [distances(points[0],p) for p in points[1:]]
    bits = ''.join(str(int(xyz>=.010)+2*int(z>=.030)+4*int(xy>=.100)) for xy,z,xyz in measured)
    xy,z,_ = zip(*measured)
    return dict(bits=bits,peak_xy_um=round(1e6*max(xy)),peak_up_um=round(1e6*max(0.,max(z))),
                end_xy_um=round(1e6*xy[-1]),final_xy_um=round(1e6*distances(points[0],final)[0]))


def events(measured,fingers):
    """Return 1-based local times. Grasp must still be present at the lift/transport sample."""
    fields = ('peak_xy_um','peak_up_um','end_xy_um','final_xy_um')
    need(set(measured)==set(fields)|{'bits'} and all(type(measured[k]) is int and measured[k]>=0 for k in fields)
         and measured['end_xy_um']<=measured['peak_xy_um'],'invalid displacement summary')
    bits = measured['bits']
    need(type(bits) is type(fingers) is str and len(bits)==len(fingers)>=3 and
         re.fullmatch('[01357]+',bits) and re.fullmatch('[0-3]+',fingers),'invalid synchronized series')
    for k,flag,threshold in [('peak_xy_um',4,100000),('peak_up_um',2,30000),('end_xy_um',4,100000)]:
        sample = bits[-1:] if k=='end_xy_um' else bits
        hit = any(int(v)&flag for v in sample)
        # Summaries are rounded to micrometres. Event bits use the unrounded values.
        need((measured[k]>=threshold if hit else measured[k]<=threshold),'threshold contradiction')
    grip = {i for i in range(3,len(bits)+1) if fingers[i-3:i]=='333'}
    raised = {i for i,v in enumerate(bits,1) if int(v)&2}
    displaced = {i for i,v in enumerate(bits,1) if v!='0'}
    moved = {i for i,v in enumerate(bits,1) if v=='7'}
    return dict(departed=min(displaced,default=None),grip=min(grip,default=None),
                lift=min(grip&raised,default=None),carry=min(grip&moved,default=None)),grip&moved,moved


def diagnose(motion,contacts,origin,containment):
    """containment: bit 0 original-box predicate, bit 1 direct object/box contact."""
    need(origin in ('basket','tray') and set(motion)==set(contacts)==set(BODIES) and
         type(containment) is str and re.fullmatch('[0-3]+',containment) and
         all(len(contacts[k])==len(containment) for k in BODIES),'unmatched channels')
    rows = {k:events(motion[k],contacts[k]) for k in BODIES}
    inside = {i for i,v in enumerate(containment,1) if v=='3'}
    joint = rows[origin][1]&rows['a'][2]&inside
    return dict(by_body={k:v[0] for k,v in rows.items()},joint=min(joint,default=None),
                joint_samples=len(joint),joint_no_grip=bool(joint) and rows['a'][0]['grip'] is None)


def measure_row(row,motion):
    t,d = row['ticket'],row['physical']
    need(t['arm'] in ('both','reroute_b') and t['branch'] in ('ap-br','ar-bp') and
         row['replay']==pin(d) and d['sim_us']==42_000_000,'not a verified reversal pair')
    s = d['streams']
    box = 'tray' if t['branch']=='ap-br' else 'basket'
    a,b = t['scene'].split('--')[2:]
    names = [a,b,'wooden_tray','basket']
    fingers = {k:s['fingers'][v+'_1'][280:560] for k,v in zip(BODIES,names,strict=True)}
    need(all(len(v)==280 for v in fingers.values()),'incomplete window')
    flags = diagnose(motion,fingers,box,s['atoms'][t['branch'][:2]][280:560])
    ev = flags['by_body']['a']
    need([ev[k] for k in ('grip','lift','carry')]==d['events'][1],'target event mismatch')
    return dict(source=t['key'],parent=row['replay'],origin=box,motion=motion,events=flags)
