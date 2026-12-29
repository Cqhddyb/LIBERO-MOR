"""Evaluate repeated square observations. Neither pixels nor masks are sent to this reader."""
from collections import Counter
from hashlib import sha256
import json
import math
import re

PLAN = 'bdb2958aea5bd3bdb75fb5acb19f04ce9ae3b0c5e7ee67b5927bba858511b2da'
CAMERAS = ('agentview','robot0_eye_in_hand')
FIELDS = {'color','depth','K','T','eef_xyzw','fingers'}
ROOMS = ('main','kitchen','living','study')
MINIMUM = math.ceil(12*256**2/96**2)


def need(ok,message):
    if not ok:
        raise ValueError(message)


def pin(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def valid(x):
    return type(x) is str and re.fullmatch('[0-9a-f]{64}',x) and x!='0'*64


def ticket(job):
    return dict(plan=PLAN,key=job['key'],slot=job['slot'],goal=job['goal'],request=job['request'])


def inspect(sample):
    need(set(sample)=={'views','pixels','mask'} and set(sample['views'])==set(CAMERAS),'missing camera')
    for v in sample['views'].values():
        need(set(v)=={'fields','roundtrip_px','valid_depth'} and set(v['fields'])==FIELDS and
             all(valid(val) for val in v['fields'].values()) and type(v['roundtrip_px']) is float and
             0<=v['roundtrip_px']<1e-5 and type(v['valid_depth']) is int and v['valid_depth']==65536,'invalid view')
    a,b = [sample['views'][k]['fields'] for k in CAMERAS]
    need(all(a[k]==b[k] for k in ('eef_xyzw','fingers')) and all(a[k]!=b[k] for k in ('T','color','depth')),
         'same camera twice or different proprioception')
    counts = sample['pixels']
    need(type(counts) is list and len(counts)==5 and all(type(c) is int and c>=0 for c in counts) and
         sum(counts)<=65536 and valid(sample['mask']),'mask counts')
    return [i for i,c in enumerate(counts[:4]) if c<MINIMUM]


def validate(j,r):
    need(set(r)=={'ticket','reset','trace','end','after','first','second','samples','engine'} and
         pin(ticket(j))==pin(r['ticket']) and r['reset']==j['reset'] and r['trace']==j['trace'] and
         r['end']==j['end']==r['after'] and r['engine']=='mesa-llvmpipe' and
         type(r['samples']) is int and r['samples']==0,'identity, profile or state mismatch')
    weak = inspect(r['first'])
    need(pin(r['first'])==pin(r['second']),'unstable capture')
    return weak


def group(jobs,rows):
    need(len(jobs)==len(rows)==4 and [j['goal'] for j in jobs]==['ap-bp','ap-br','ar-bp','ar-br'] and
         len({(j['slot'],j['reset']) for j in jobs})==1,'wrong square')
    flags = [validate(j,r) for j,r in zip(jobs,rows,strict=True)]
    need(len({pin(r['first']) for r in rows})==1,'camera or mask changed with instruction')
    return flags[0]


def summary(roster,rows,unmeasured):
    need(len(roster)==151 and len(rows)==604,'full roster required')
    selected,failures = [],{}
    colors = set()
    for i,(slot,jobs) in enumerate(sorted(roster.items())):
        block = rows[4*i:4*i+4]
        weak = group(jobs,block)
        colors.add(block[0]['first']['views']['agentview']['fields']['color'])
        if weak:
            failures[str(slot)] = weak
        else:
            selected.extend(jobs)
    need(len(colors)==151,'duplicate front image across starts')
    all_jobs = [j for jobs in roster.values() for j in jobs]
    def census(tasks):
        ids = {j['semantic'] for j in tasks}
        frequency = Counter(len({j['room'] for j in tasks if j['semantic']==k}) for k in ids)
        return dict(starts=len({j['slot'] for j in tasks}),requests=len(tasks),semantics=len(ids),
                    not_in_262=len(ids&set(unmeasured)),not_in_262_requests=sum(j['semantic'] in unmeasured for j in tasks),
                    surfaces_by_meaning={str(i):frequency[i] for i in range(1,5)})
    def split(tasks):
        return dict(all=census(tasks),by_room={k:census([j for j in tasks if j['room']==k]) for k in ROOMS})
    return dict(schema='square-two-camera-audit-v1',plan=PLAN,receipts=pin(rows),backend='mesa-llvmpipe',
                starts=151,requests=604,repeated_view_pairs=1208,max_error_px=max(v['roundtrip_px'] for r in rows
                for v in r['first']['views'].values()),minimum_front_pixels=MINIMUM,
                minima=[min(row['first']['pixels'][i] for row in rows) for i in range(5)],
                before=split(all_jobs),admitted=split(selected),below_threshold=failures,
                accepted_slots=sorted({j['slot'] for j in selected}),native_hardware_gate=None,policy_calls=0,score=None)
