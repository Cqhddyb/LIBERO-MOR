"""Standard-library, offline recount. This does not replay private state or raw images."""
from collections import Counter,defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
PLAN = '2ffc5e122053b7ecbdd0842469f885de10cfbad9a45663f90fc13702922103ae'
PILOT = '3bfbc038529eadbc324284c0fd2aaba2b729ee0ba8eb31fd58a06498e2db45d0'


def need(ok,why):
    if not ok:
        raise ValueError(why)


def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def read(file,pin=None):
    raw = (HERE/file).read_bytes()
    raw = gzip.decompress(raw) if file.endswith('.gz') else raw.replace(b'\r\n',b'\n')
    obj = json.loads(raw)
    need(raw==encode(obj)+b'\n' and (pin is None or sha256(raw[:-1]).hexdigest()==pin),'content changed')
    return obj


def reasons(data):
    state = data['state']
    need(all(re.fullmatch('[0-9a-f]{64}',v) for v in (data['initial'],state['trace'],state['end'])),'state')
    need(bool(state['moving'])==(state['mm']>5 or state['degrees']>5),'moving flag')
    why = {k for k in ('moving','off_surface','contact','true_predicates') if state[k]}
    why.update(k for k in ('not_nearest','robot_contacts') if data[k])
    why.update(k for k,n in {'drift_mm':25,'tilt_deg':20,'slot_mm':35}.items() if max(data[k])>n)
    if min(data['hits'][:4])<12:
        why.add('sightline')
    if data['support']!=[[0,1,2,3,4]]*11:
        why.add('continuous_support')
    return why


def recount(doc,plan,pilot):
    rows = doc['rows']
    need(len(rows)==(4 if pilot else 180),'incomplete')
    by_room = Counter()
    seen = defaultdict(set)
    ok,bad = [],{}
    for i,r in enumerate(rows):
        j = plan['jobs'][i]
        expected = dict(plan=PLAN,slot=i,stage='cpu',start=j['start_id'],tasks=j['tasks'])
        need(encode(r['ticket'])==encode(expected),'unbound pair')
        room = j['scene'].split('--')[1]
        x,y = r['branches']
        why = reasons(x)|reasons(y)
        if encode(x)!=encode(y):
            why.add('branch_mismatch')
        if why:
            bad[str(i)] = sorted(why)
            continue
        ok.append(i)
        by_room[room] += 1
        for t in j['tasks']:
            seen[t['semantic_id']].add(room)
    hist = {str(k):[0]*5 for k in range(3)}
    for m,n in plan['prior_surfaces'].items():
        hist[str(n)][len(seen.get(m,()))] += 1
    expected = dict(plan=PLAN,stage='cpu',pilot=pilot,passed=ok,rejected=bad,graphs=sum(by_room.values()),
                    requests=sum(map(len,seen.values())),semantic_sets=len(seen),by_room=dict(by_room),
                    by_previous_surfaces=hist,robot_witnesses=0,policy_calls=0)
    need(encode(expected)==encode({k:v for k,v in doc.items() if k!='rows'}),'inconsistent counts')
    return dict(rooms=dict(by_room),qualified=len(ok),requests=2*len(ok),overlapping_failures=dict(Counter(
                name for reasons_ in bad.values() for name in reasons_)),eligible_meanings_by_history=hist,
                single_surface_candidates_with_added_table=58-hist['1'][0],policy_calls=0)


def check(pin=None):
    plan = read('plan.json',PLAN)
    pilot = read('cpu_pilot.json',PILOT)
    first = recount(pilot,plan,True)
    if pin is None:
        return first
    need(re.fullmatch('[a-f0-9]{64}',pin),'expected a full panel digest')
    doc = read('cpu.json.gz',pin)
    need(encode(doc['rows'][:4])==encode(pilot['rows']),'pilot overwritten')
    return recount(doc,plan,False)


if __name__=='__main__':
    print(json.dumps(check(*sys.argv[1:]),sort_keys=True))
