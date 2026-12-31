"""Standard-library check of every role and charge. No benchmark imports."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEAL = 'bd39c8d3c6d8bd66b5b0d28e3e9375cee70f3a44d0542c3018a889918f02f408'
ARMS = ('direct','fixed','hybrid','takeover')


def check(ok):
    if not ok:
        raise ValueError('role, charge or report disagrees with the source')


def audit(items, summary):
    counts, calls, ns = Counter(), Counter(), Counter()
    wait = wall = sim = 0
    for source, result in items:
        wire = source['wire']
        arm = wire['arm']
        check(wire['key']==result['key'] and len(wire['rows'])==28)
        wall += wire['wall_ns']
        sim += wire['sim_ns']
        ns['other'] += wire['other_ns']
        counts['grants_returned'] += len(wire['grants'])
        for i,(row,read,entry) in enumerate(zip(wire['rows'],source['record']['reads'],result['by_decision'],strict=True)):
            # Closed-form permissions, independent of the writer function used by the scorer.
            odd = i % 2 == 1
            start = wire['rows'][i-i%2]['delegate']
            writable = arm in ('hybrid','takeover') and (not odd or (arm=='takeover' and start))
            skill = arm=='fixed' or (arm in ('hybrid','takeover') and start and
                                   (not odd or arm=='hybrid' or row['delegate']))
            check(row['writer']==entry['writer']==('skill' if skill else 'direct') and row['tick']==entry['tick']==i*10)
            check(entry['vote_can_change_writer'] is writable)
            change = writable and any(x!=y for x,y in zip(row['skill'],row['upper'],strict=True))
            check(entry['vote_can_change_command'] is change)
            counts.update(decisions=1,replies=2,skill_writes=int(skill),upper_writes=int(not skill),
                          vote_can_change_writer=int(writable),vote_can_change_command=int(change))
            part = row['ns']
            used = 'skill_wait' if skill else 'upper_wait'
            role = 'upper_route_only' if skill and writable else 'neither_now'
            check(entry['non_writer']==role)
            for key in ('upper_wait','skill_wait'):
                label = 'writer' if key==used else role
                calls[label] += 1
                wait += part[key]
                ns[label] += part[key]
                check(entry['wait_ns'][label]==part[key])
            check(sum(entry['wait_ns'].values())==part['upper_wait']+part['skill_wait'])
            ns.update(camera=read['camera_ns'],packet_rest=part['packet']-read['camera_ns'],dispatch=part['dispatch'])
    for k,c in [('counts',counts),('control_parts_ns',ns),('reply_roles',calls)]:
        check(all(c[key]==v for key,v in summary[k].items()) and not set(c).difference(summary[k]))
    check(summary['actor_wait_ns']==wait and summary['sim_ns']==sim and summary['wall_ns']==wall==sum(ns.values()))


def main():
    source = json.loads(gzip.decompress((HERE.parent/'codex-341-rua-physical-pipes/physical.json.gz').read_bytes()))
    card = json.loads((HERE/'budget.json').read_bytes())
    check(sha256(json.dumps(source,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()==SEAL==card['source_341'])
    check(card['deployment_time_ns'] is card['task_score'] is None and len(source['trials'])==8 and len(card['by_quartet'])==2)
    everything = []
    for i, group in enumerate(card['by_quartet']):
        items = [(trial,group['arms'][trial['wire']['arm']]) for trial in source['trials'][4*i:4*i+4]]
        for item in items:
            audit([item],item[1]['totals'])
        audit(items,group['totals'])
        everything.extend(items)
    for k in ARMS:
        audit([pair for pair in everything if pair[0]['wire']['arm']==k], card['by_permission'][k])
    audit(everything,card['totals'])
    print('224 decisions, 448 replies; matched all roles, charges, per-arm and full totals')


if __name__=='__main__':
    main()
