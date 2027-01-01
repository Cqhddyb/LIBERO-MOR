"""Time from a different writer to sustained target separation in matched 20 Hz OSC trials.

No simulator or model. Supply the SAME certified reset, request and predecision history.
This module describes archived responses. It never certifies those prerequisites or
infers a counterfactual for a branch that was not executed.
"""
from hashlib import sha256
import struct

N = 280
H = 20
DECISION = 160
THRESHOLDS = (500,1000,2000,5000)  # micrometers


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(data):
    return sha256(data).hexdigest()


def first(seq):
    return next((i for i,v in enumerate(seq,1) if v),None)


def commands(raw, trace):
    """Extract actual numerical commands from a trusted, replay-backed private lane."""
    require(type(raw) is bytes and len(raw)==28*N and sha(raw)==trace['commands'], 'unexpected actuator tape')
    require([sha(raw[i:i+28*H]) for i in range(0,len(raw),28*H)]==[b['applied'] for b in trace['blocks']],
            'changed applied block')
    vals = list(struct.iter_unpack('<7f',raw))
    require(all(-1<=x<=1 for r in vals for x in r),'invalid OSC')
    return vals


def differences(left,right,x,y):
    a,b = commands(left,x),commands(right,y)
    wire = [left[i:i+28]!=right[i:i+28] for i in range(0,len(left),28)]
    any_axis = [u!=v for u,v in zip(a,b)]  # do not count +0/-0 as a different physical input
    result = dict(left=x['commands'],right=y['commands'],first_wire=first(wire),first_action=first(any_axis),
                  wire_steps=sum(wire),action_steps=sum(any_axis))
    for name,sl in [('xyz',slice(3)),('rotation',slice(3,6)),('grip',slice(6,7))]:
        changes = [u[sl]!=v[sl] for u,v in zip(a,b)]
        result[name] = dict(first=first(changes),steps=sum(changes))
    return result


def verify_difference(d,x,y):
    """Check disclosed bounds. Exact within-block timing additionally requires the raw tapes."""
    axes = ('xyz','rotation','grip')
    require(set(d)=={'left','right','first_wire','first_action','wire_steps','action_steps',*axes}
            and d['left']==x['commands'] and d['right']==y['commands'],'unbound comparison')
    differing = [u['applied']!=v['applied'] for u,v in zip(x['blocks'],y['blocks'],strict=True)]
    def valid(k,n):
        return (type(n) is int and (n==0 and k is None or n>0 and type(k) is int and DECISION<k<=N
                and differing[(k-1)//H] and n<=sum(differing[(j-1)//H] for j in range(k,N+1))))
    require(valid(d['first_wire'],d['wire_steps']) and valid(d['first_action'],d['action_steps']) and
            sum(differing)<=d['wire_steps'] and d['action_steps']<=d['wire_steps'] and
            (d['left']==d['right'])==(not any(differing)) and
            (None if d['first_wire'] is None else (d['first_wire']-1)//H+1)==first(differing),
            'not consistent with public command commitments')
    events = []
    for k in axes:
        z = d[k]
        require(set(z)=={'first','steps'} and valid(z['first'],z['steps']) and
                z['steps']<=d['action_steps'],'invalid channel evidence')
        if z['steps']:
            events.append(z['first'])
    require(min(events,default=None)==d['first_action'] and d['action_steps']<=sum(d[k]['steps'] for k in axes)
            and all(t>=d['first_wire'] for t in events), 'inconsistent first action')
    return first(differing)


def sustained(square_distances, threshold):
    """First complete run, not the first isolated jitter sample. Ticks are one-based."""
    require(threshold in THRESHOLDS and type(threshold) is int, 'unregistered threshold')
    streak = 0
    for j,d in enumerate(square_distances,1):
        streak = streak+1 if d>=threshold**2 else 0
        if streak==3:
            return dict(onset=j-2,confirmed=j)
    return dict(onset=None,confirmed=None)


def response(x,y,u,v,delta,*,target):
    """Compare verified archived block traces x,y and signal lists u,v.

    Signals: 3 x [dx,dy,dz in micrometers,tilt in millidegrees] then touch,
    pad, support and nominal masks. target is the physical object index (0..2).
    """
    require(type(target) is int and target in range(3), 'physical order required')
    for rows,t in ((u,x),(v,y)):
        require(len(rows)==N and len(t['blocks'])==N//H and all(len(r)==16 and
                all(type(q) is int and abs(q)<=10**7 for q in r) and 0<=r[12]<8 for r in rows), 'bad signals')
        require(all(b['at']==i*H and b['writer'] in ('skill','direct') for i,b in enumerate(t['blocks'])),
                'wrong time base')
    require(x['screen']==y['screen'] and u[:DECISION]==v[:DECISION], 'unmatched reset or predecision history')
    blocks = list(zip(x['blocks'],y['blocks'],strict=True))
    require(all(a[k]==b[k] for a,b in blocks[:DECISION//H] for k in ('packet','writer','applied','selected')) and
            blocks[DECISION//H][0]['packet']==blocks[DECISION//H][1]['packet'], 'unmatched decision packet')
    changed = verify_difference(delta,x,y)
    writer = next((a['at']+1 for a,b in blocks if a['writer']!=b['writer']),None)
    altered = delta['first_action']
    require(changed is None or writer is not None and writer<=(changed-1)*H+1, 'earlier change than writer')
    cutoff = N if altered is None else altered-1
    require(u[:cutoff]==v[:cutoff], 'response before any numerical command difference')
    j = 4*target
    d2 = [sum((a[j+k]-b[j+k])**2 for k in range(3)) for a,b in zip(u,v)]
    hit = first((a[12]^b[12]) & (1<<target) for a,b in zip(u,v))
    levels = {str(t):sustained(d2,t) for t in THRESHOLDS}
    onset = levels['1000']['onset']
    return dict(first_writer=writer,first_different_block=changed,first_target_contact_difference=hit,
                first_pose_difference=first(d2),first_action=altered,responses_um=levels,
                onset_minus_action_ticks=None if onset is None else onset-altered,
                confirmation_after_decision_ms=None if onset is None else (onset+2-DECISION)*50)
