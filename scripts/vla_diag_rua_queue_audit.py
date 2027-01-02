"""At acceptance deadlines, separate shared service contention from the worker call.

Read-only, one clock domain and one service pool. Never reconstruct a hold from a
call duration: the receiver must say what was actually delivered on every tick.
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

SCHEMA = 'rua-shared-service-v1'
STAMPS = ('start','queued','acquired','invoke','reply','released','end')
PHASES = ('queue_busy','queue_unconfirmed','worker','upper_other','outside')
ROLES = {'H':'held','W':'written'}


def require(test,message):
    if not test:
        raise ValueError(message)


def number(v):
    return type(v) is int and 0 <= v < 2**63


def label(v):
    return type(v) is str and re.fullmatch('[A-Za-z0-9][A-Za-z0-9._-]{0,95}',v) is not None


def load(raw, seal):
    def unique(pairs):
        result = dict(pairs)
        require(len(result)==len(pairs),'duplicate JSON field')
        return result
    require(sha256(raw).hexdigest()==seal,'wrong file digest; hash the exact bytes')
    return json.loads(raw.decode('utf-8'),object_pairs_hook=unique)


def roster(plan):
    require(type(plan) is dict and set(plan)=={'schema','service','clock','slots','sessions'} and
            plan['schema']==SCHEMA and label(plan['clock']) and type(plan['service']) is str and
            re.fullmatch('[0-9a-f]{64}',plan['service']) and number(plan['slots']) and plan['slots']>0 and
            type(plan['sessions']) is list and plan['sessions'], 'invalid admission plan')
    out = {}
    for item in plan['sessions']:
        require(type(item) is dict and set(item)=={'id','ticks','step_ns'} and label(item['id']) and
                item['id'] not in out and all(number(item[k]) and item[k]>0 for k in ('step_ns','ticks')),
                'invalid or duplicated planned session')
        out[item['id']] = item
    return out


def inventory(plan,pin,proof):
    specs = roster(plan)
    require(type(proof) is dict and set(proof)=={'plan','sessions'} and proof['plan']==pin and
            type(proof['sessions']) is list and len(proof['sessions'])==len(specs), 'wrong schedule or plan pin')
    sessions,occupancy = {},defaultdict(list)
    for row in proof['sessions']:
        require(type(row) is dict and set(row)=={'id','clock','first_ns','ticks','calls','requests'} and
                label(row['id']) and row['id'] in specs and row['id'] not in sessions and
                row['clock']==plan['clock'] and number(row['first_ns']), 'unknown session or clock')
        spec = specs[row['id']]
        require(type(row['ticks']) is str and len(row['ticks'])==spec['ticks'] and
                set(row['ticks']) <= ROLES.keys() and type(row['calls']) is list and
                number(row['requests']) and len(row['calls'])==row['requests'], 'unknown delivery or incomplete trace')
        last = row['first_ns']+(spec['ticks']-1)*spec['step_ns']
        require(number(last),'invalid final deadline')
        previous = 0
        for n,c in enumerate(row['calls']):
            require(type(c) is dict and set(c)=={'slot','index',*STAMPS} and all(map(number,c.values())) and
                    c['index']==n and c['slot'] < plan['slots'], 'unexpected slot or call number')
            ts = [c[k] for k in STAMPS]
            require(previous <= ts[0] <= last and ts==sorted(ts) and c['invoke']<c['reply'],
                    'bad time order, duplicate or concurrent call within one session')
            previous = c['end']
            occupancy[c['slot']].append((c['acquired'],c['released']))
        sessions[row['id']] = row
    edges = Counter()
    for spans in occupancy.values():
        spans.sort()
        require(all(a[1] <= b[0] for a,b in zip(spans,spans[1:])), 'overlapping service grants')
        for begin,end in spans:
            edges[begin] += 1
            edges[end] -= 1
    stamps = sorted(edges)
    counts = [0]
    for at in stamps:
        counts.append(counts[-1]+edges[at])
    return specs,sessions,lambda at:counts[bisect_right(stamps,at)]


def classify(row, spec, slots, busy):
    calls = row['calls']
    counts = {k:dict.fromkeys(PHASES,0) for k in ROLES.values()}
    points = []
    j = 0
    for i,receipt in enumerate(row['ticks']):
        at = row['first_ns'] + i*spec['step_ns']
        while j < len(calls) and calls[j]['end'] <= at:
            j += 1
        kind = 'outside'
        if j < len(calls) and calls[j]['start'] <= at:
            c = calls[j]
            if c['queued'] <= at < c['acquired']:
                # The instance is waiting and cannot simultaneously occupy a slot.
                kind = 'queue_busy' if busy(at) == slots else 'queue_unconfirmed'
            elif c['invoke'] <= at < c['reply']:
                kind = 'worker'
            else:
                kind = 'upper_other'
        counts[ROLES[receipt]][kind] += 1
        if kind=='queue_busy':
            points.append([i+1,j,receipt])
    return dict(id=row['id'],ticks=len(row['ticks']),calls=len(calls),busy_deadlines=points,
                queue_ns=sum(c['acquired']-c['queued'] for c in calls),
                worker_ns=sum(c['reply']-c['invoke'] for c in calls), **counts)


def audit(plan_bytes,pin,ledger_bytes,seal):
    plan,proof = load(plan_bytes,pin), load(ledger_bytes,seal)
    specs,sessions,busy = inventory(plan,pin,proof)
    reports = [classify(sessions[k],s,plan['slots'],busy) for k,s in specs.items()]
    totals = {r:{k:sum(v[r][k] for v in reports) for k in PHASES} for r in ROLES.values()}
    return dict(schema=SCHEMA,plan=pin,ledger=seal,slots=plan['slots'],service=plan['service'],
                sessions=reports,totals=totals,policy_score=None,
                notice='Recorded receiver deadlines only. Worker includes IPC. No refund or model score.')


def configure(cmd):
    group = cmd.add_mutually_exclusive_group(required=True)
    group.add_argument('--example',type=int,choices=(1,3),metavar='SLOTS')
    group.add_argument('--plan',type=Path)
    cmd.add_argument('--pin')
    cmd.add_argument('--ledger',type=Path)
    cmd.add_argument('--seal')
    cmd.add_argument('--export',type=Path,help='write the example input files to a new directory')
    cmd.add_argument('--text',action='store_true')
    cmd.add_argument('--out',type=Path)


def run(args):
    if args.example:
        require(args.pin is args.ledger is args.seal is None, 'cannot substitute example inputs')
        kit = Path(__file__).resolve().parents[1]/'experiments/shared/codex-497-rua-service-contention'
        sys.path.insert(0,str(kit))
        from portable497 import example
        packet,doc = example(args.example)
        doc['fixture'] = 'synthetic concurrent receivers; measured timings'
        if args.export:
            args.export.mkdir()
            for key,raw in zip(('plan','ledger'),packet):
                with (args.export/(key+'.json')).open('xb') as stream:
                    stream.write(raw)
    else:
        require(args.pin and args.ledger and args.seal and not args.export, 'provide pin, ledger and seal')
        doc = audit(args.plan.read_bytes(),args.pin,args.ledger.read_bytes(),args.seal)
    result = json.dumps(doc,sort_keys=True,separators=(',',':'))
    if args.out:
        with args.out.open('xb') as stream:
            stream.write((result+'\n').encode())
    if not args.text:
        print(result)
        return
    print(doc.get('fixture','External host records; clock origin and provenance not certified.'))
    print(doc['notice'])
    print('slots',doc['slots'],'|',*PHASES)
    for key in ROLES.values():
        print(key,*(doc['totals'][key][k] for k in PHASES))
    print('plan',doc['plan'],'ledger',doc['ledger'])
