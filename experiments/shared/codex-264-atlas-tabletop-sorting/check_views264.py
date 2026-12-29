"""Independent evidence-only check for the paired two-view screen."""
from collections import Counter
from hashlib import sha256
import json
import re
import sys

from independent264 import PLAN, check, encode, need, read

PARENT = '101c0ab00208ca424c3028fe64d3ee13fac18f642d91b94e1f52d852fae86103'


def recount(doc,pilot):
    check(PARENT)
    phys = read('cpu.json.gz',PARENT)
    plan = read('plan.json',PLAN)
    ids = phys['passed'][:1] if pilot else phys['passed']
    need(len(doc['rows'])==len(ids) and doc['hardware']==['NVIDIA GeForce RTX 4090','595.84'],'cohort or renderer')
    passed,bad,minimum = [],{},[]
    goals,rooms = Counter(),Counter()
    for i,r in zip(ids,doc['rows'],strict=True):
        parent = phys['rows'][i]
        t = dict(parent['ticket'],stage='egl',physical=sha256(encode(parent)).hexdigest())
        need(encode(t)==encode(r['ticket']) and set(r)=={'branches','ticket'},'unverified camera assignment')
        a,b = r['branches']
        issues = set()
        for v,source in zip([a,b],parent['branches'],strict=True):
            need(set(v)=={'trace','end','rgb','pixels','samples','passed'} and type(v['passed']) is bool and
                 type(v['samples']) is int and set(v['rgb'])=={'agentview','robot0_eye_in_hand'} and
                 all(re.fullmatch('[0-9a-f]{64}',h) for h in [v['trace'],v['end'],*v['rgb'].values()]),'malformed view')
            if not v['passed'] or any(source['state'][k]!=v[k] for k in ('trace','end')):
                issues.add('cpu_mismatch')
            if v['samples'] or len(set(v['rgb'].values()))!=2:
                issues.add('camera_setup')
            px = v['pixels']
            need(len(px)==5 and sum(px)<=65536 and all(type(n) is int and n>=0 for n in px),'bad segmentation')
            if min(px[:4])*96**2<12*256**2:
                issues.add('pixels')
        if (a['rgb'],a['pixels'])!=(b['rgb'],b['pixels']):
            issues.add('image_mismatch')
        if issues:
            bad[str(i)] = sorted(issues)
        else:
            passed.append(i)
            minimum.append(min(a['pixels'][:4]))
            goals.update(x['semantic_id'] for x in t['tasks'])
            rooms[plan['jobs'][i]['scene'].split('--')[1]] += 1
    hist = {str(k):[0]*5 for k in range(3)}
    for m,old in plan['prior_surfaces'].items():
        hist[str(old)][goals[m]] += 1
    expected = dict(plan=PLAN,stage='egl',parent=PARENT,hardware=doc['hardware'],pilot=pilot,passed=passed,
                    rejected=bad,graphs=len(passed),requests=2*len(passed),semantic_sets=len(goals),
                    by_room=dict(rooms),by_previous_surfaces=hist,policy_calls=0,robot_witnesses=0)
    need(encode(expected)==encode({k:v for k,v in doc.items() if k!='rows'}),'summary discrepancy')
    return dict(eligible=len(passed),minimum_pixels=min(minimum,default=None),rooms=dict(rooms),
                prior_single_with_added_table=58-hist['1'][0],rejected=bad)


if __name__=='__main__':
    need(len(sys.argv) in (2,3),'pilot pin and optional full pin')
    first = read('egl_pilot.json',sys.argv[1])
    print(json.dumps(recount(first,True),sort_keys=True))
    if len(sys.argv)==3:
        final = read('egl.json.gz',sys.argv[2])
        need(encode(final['rows'][:1])==encode(first['rows']),'pilot drift')
        print(json.dumps(recount(final,False),sort_keys=True))
