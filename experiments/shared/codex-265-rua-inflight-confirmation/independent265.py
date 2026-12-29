"""Compare physical witnesses with command receipts. Standard library only."""
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
PLAN = '84727439d9b70b726c37785eeb6b5bb2b064f8a18e90f14348a12beb86a2ad61'


def require(ok,message):
    if not ok:
        raise ValueError(message)


def enc(data):
    return json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def digest(data):
    return sha256(data).hexdigest()


def read(name,pin):
    raw = (HERE/name).read_bytes().replace(b'\r\n',b'\n')
    doc = json.loads(raw)
    require(raw==enc(doc)+b'\n' and digest(raw[:-1])==pin,'archive or pin changed')
    return doc


def tape(n):
    values = [-.875,-.125,-0.,0.,.0625]
    return b''.join(struct.pack('<7f',(t-9)/256,(10-t)/512,.03125,(t%5-2)/128,(t%3-1)/128,-1/128,
                                values[t%5]) for t in range(n))


def recount(doc):
    plan = read('plan.json',PLAN)
    require(doc['plan']==PLAN and type(doc['pilot']) is bool and len(doc['surfaces'])==(1 if doc['pilot'] else 4)
            and plan['commands']==digest(tape(20)),'wrong plan')
    results = {}
    for writer in ('direct','skill'):
        pairs,different,changed,ambiguous,confirmed,observed,outer,entered = 0,0,0,0,0,0,0,0
        deltas = []
        for i,group in enumerate(doc['surfaces']):
            require(group['key']==plan['starts'][i] and len(group['trials'])==14,'wrong surface or trial count')
            ref = group['native']
            require(len(ref['states'])==len(ref['joints'])==21 and ref['states'][0]==group['key']['reset']
                    and len(ref['arm_delta_rad'])==20 and ref['commands']==plan['commands'],'native mismatch')
            bucket = {}
            for row,case in zip(group['trials'],plan['cases'],strict=True):
                w,side,k = case
                require(enc([row['writer'],row['side'],row['position']])==enc(case),'trial order')
                if writer!=w:
                    continue
                n = row['witness']['ticks']
                host = row['host']
                r = host['receipt']
                require(type(n) is int and 4<=n<=20 and r['writer']==writer and (r['start'],r['requested'])==(4,12),
                        'invalid evidence')
                part = {s:ref[s][:n+1] for s in ('states','joints')}
                part.update(commands=digest(tape(n)),arm_delta_rad=ref['arm_delta_rad'][:n])
                require(digest(enc(part))==row['prefix'] and row['witness']['commands']==part['commands'],
                        'not a native command and state prefix')
                if k is None:
                    require(r['status']=='completed' and r['executed']==r['acknowledged']==12 and n==20
                            and host['can_continue'] is True and host['confirmed_at_check']==16 and
                            host['confirmed_final']==20 and host['callback_entries']==12,'lost outer acknowledgement')
                    outer += 1
                else:
                    require(r['status']=='unknown' and r['executed'] is None and r['acknowledged']==k-1 and
                            host['confirmed_at_check']==host['confirmed_final']==4+r['acknowledged'] and
                            host['can_continue'] is False and host['callback_entries']==k and
                            n==host['confirmed_final']+int(side=='after'),'callback loss')
                    bucket.setdefault(k,{})[side] = row
                    ambiguous += 1
                    entered += host['callback_entries']
                    confirmed += r['acknowledged']
                    observed += n-4
                grants = host['grants']
                require(len(grants)==int(w=='skill'),'unexpected grant count')
                for event in grants:
                    require(event['returned'] is (k is None) and event['physical_can_act'] is (k is None) and
                            event['start']==4 and event['limit']==16 and event['end']==host['confirmed_at_check'] and
                            event['reason']==('completed' if k is None else 'unknown'),'incorrect return')
            require(set(bucket)=={1,6,12},'incomplete probes')
            for k,twins in bucket.items():
                a,b = twins['before'],twins['after']
                n = a['witness']['ticks']
                require(enc(a['host'])==enc(b['host']) and b['witness']['ticks']==n+1,'not a matched pair')
                pairs += 1
                different += int(ref['states'][n]!=ref['states'][n+1])
                changed += int(ref['joints'][n]!=ref['joints'][n+1])
                delta = ref['arm_delta_rad'][n]
                require(type(delta) is float and math.isfinite(delta) and delta>=0,'invalid position difference')
                deltas.append(delta)
        results[writer] = dict(fault_trials=ambiguous,same_host_different_execution=pairs,different_state=different,
            different_joint_bytes=changed,positive_joint_delta=sum(v>0 for v in deltas),
            max_abs_arm_change_rad_range=[min(deltas),max(deltas)],entered_middle=entered,
            confirmed_middle=confirmed,applied_middle=observed,outer_receipts_resolved=outer)
    return results


if __name__=='__main__':
    require(len(sys.argv)==3 and sys.argv[1] in ('pilot','complete'),'phase and pin required')
    print(json.dumps(recount(read(sys.argv[1]+'.json',sys.argv[2])),sort_keys=True))
