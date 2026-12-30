"""Check 311 and 313 first. Recount all four arms from the recorded physical streams."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/'codex-313-rua-required-switch'
sys.path[:0] = [str(OLD),str(HERE.parents[2]/'scripts')]
import audit313 as prior
from audit313 import raw,need,pin
import vla_diag_rua_decision_limits as limits

ARMS = ['keep','reroute_b','regrasp_a','both']


def check_recorded(rows,bank,doc,old):
    """Independently parameterize columns by KEEP/REVERSE relative to the actual first dispatch."""
    need(doc['ledger']==old['ledger']==pin(rows) and doc['bank']==pin(bank) and
         doc['positions']==len(rows)==584 and doc['resets']==146 and all(doc[k]==old[k]
         for k in ('invalid_first','invalid_second')),'ledger mismatch')
    cells = []
    for j,r in enumerate(rows):
        reg,d = r['registration'],r['receipt']
        start,target = raw.GOALS[j//2%2],raw.GOALS[j%2]
        panel = bank[4*(j//2):4*(j//2)+4]
        need(reg['initial']==start and reg['goal']==target and [x['ticket']['arm'] for x in panel]==ARMS and
             all(x['ticket']['branch']==start for x in panel),'unmatched arms')
        physical = [raw.physical(v,target) for v in panel]
        ds = d['decisions']
        a = {'true':2,'false':0,'INVALID':None}[ds[0]['value']]
        arm = None if d['arm'] is None else ARMS.index(d['arm'])
        if arm is not None:
            need(arm//2==a//2 and (arm%2==0)==((ds[1]['value']=='true')==(start=='ap-br')),'wrong arm')
        cells.append(((*reg['objects'],target),tuple(ds[0]['rgb']),int(start!=target),a,arm,physical))
    for m,result in doc['outcomes'].items():
        classes = defaultdict(lambda:defaultdict(Counter))
        parts = Counter()
        options = remaining = forced = gains = losses = off = wait = retry = possible = 0
        for text,views,b,chosen,executed,physical in cells:
            hits = {i for i,x in enumerate(physical) if x[m]}
            requested = {b,b+2}&hits
            possible += bool(requested)
            wait += b in hits
            retry += b+2 in hits
            for field,group in [('constant',()),('user_only',text),('images_only',views),('joint',(text,views))]:
                classes[field][group].update(x//2 for x in requested)
            alive = {k//2 for k in hits}
            first_ok = chosen is not None and chosen//2 in alive
            options += bool(hits)
            remaining += first_ok
            got = executed in hits
            fixed = chosen is not None and chosen+b in hits
            forced += fixed
            gains += fixed and not got
            losses += got and not fixed
            off += got and executed%2!=b
            reason = ('finished' if got else 'no_path' if not hits else 'first_invalid' if chosen is None else
                      'first_closed' if not first_ok else 'second_invalid' if executed is None else 'second_closed')
            parts[reason] += 1
        bounds = dict(positions=len(rows),per_position=possible,wait=wait,retry=retry)
        for field,groups in classes.items():
            bounds[field] = dict(classes=len(groups),wins=sum(max(g[0],g[1]) for g in groups.values()))
        check = dict(bounds=bounds,fixed_first=forced,gains=gains,losses=losses)
        need(parts['finished']==old['outcomes'][m]['finished'] and Counter(result['partition'])==parts and
             result['any_arm']==options and result['after_first']==remaining and result['off_route_success']==off and
             result['requested_second']==check,'independent path or bound mismatch')


def build():
    old = prior.audit()
    need(pin(json.loads((OLD/'transfer.json').read_bytes()))==pin(old),'old comparison drift')
    left,_,bank = raw.inputs('transfer')
    right = prior.paired.named.read('transfer.json.gz')['submission']['records']
    result = {}
    for name,rows in [('boolean',left),('named',right)]:
        doc = limits.classic('transfer',rows)
        check_recorded(rows,bank,doc,old['participants'][name])
        result[name] = doc
    for m in limits.METRICS:
        a,b = [r['outcomes'][m] for r in result.values()]
        need(a['requested_second']['bounds']==b['requested_second']['bounds'] and
             a['any_arm']==b['any_arm'],'different available paths for the same input')
    return dict(prior=pin(old),participants=result,new_episodes=0,new_calls=0)


def verify():
    report = build()
    need(pin(json.loads((HERE/'transfer.json').read_bytes(),object_pairs_hook=limits.wire.strict_object))==pin(report),
         'archived report changed')
    return report


if __name__=='__main__':
    need(sys.argv[1:] in (['verify'],['write']),'use verify or write')
    if sys.argv[1]=='verify':
        result = verify()
    else:
        result = build()
        with (HERE/'transfer.json').open('x',encoding='utf8',newline='\n') as f:
            f.write(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+'\n')
    print(pin(result))
    for name,report in result['participants'].items():
        for metric,out in report['outcomes'].items():
            print(name,metric,out)
