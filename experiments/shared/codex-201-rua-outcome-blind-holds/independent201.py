"""Independent re-tabulation of single-goal physical windows. No host or simulator imports."""
from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import json
from math import fsum
from pathlib import Path

HERE = Path(__file__).resolve().parent
ATOMS = ('ap','ar','bp','br')
OMIT = {4,5,22,23,68,69,98,99,118,119}


def require(value):
    if not value:
        raise ValueError('unmatched independent hand-back evidence')


def get(path):
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw)


def pin(obj):
    return sha256(json.dumps(obj,allow_nan=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def pinned_card(raw,expected):
    # The registration hashes the canonical LF file including its newline.
    # In contrast, each subordinate digest commits to the array without a newline.
    raw = raw.replace(b'\r\n',b'\n')
    require(sha256(raw).hexdigest()==expected)
    doc = json.loads(raw)
    require(raw==json.dumps(doc,allow_nan=False,sort_keys=True,separators=(',',':')).encode()+b'\n')
    require(doc['complete'] is True and doc['pending']==[] and set(doc['bindings'])=={str(i) for i in range(-1,8)})
    return doc


def first_receipts(directory,expected):
    card = pinned_card((directory/'card.json').read_bytes(),expected)
    for i in range(-1,8):
        rows = get(directory/('pilot.json' if i<0 else f'shard{i}.json.gz'))
        require(type(rows) is list and rows and pin(rows)==card['bindings'][str(i)])
        yield from rows


def allocation(directory):
    jobs = get(directory/'execution.json')['jobs']
    tasks = defaultdict(list)
    for job in jobs:
        if job['budget']==280:
            tasks[job['scene'],job['init']].append(job['goal'])
    require(len(tasks)==68 and all(sorted(group)==list(ATOMS) for group in tasks.values()))
    order = ('main','kitchen','living','study')
    starts = sorted(tasks,key=lambda t:(order.index(t[0].split('--')[0]),pin(['codex-201',*t])))
    return [(s,n,ATOMS[j%4],policy) for j,(s,n) in enumerate(starts) for policy in ('tbd','molmo')]


def measurements(directory):
    # Gate probes and motion receipts coexist in 177. Only consume the registered physical shards.
    for name in ['pilot.json','shard[0-9].json.gz','interrupted*.json.gz','tail*.json.gz','remainder*.json.gz']:
        for path in sorted(directory.glob(name)):
            rows = get(path)
            require(type(rows) is list and rows and all(isinstance(r,dict) for r in rows))
            yield from rows
    if directory==HERE:
        record = get(HERE/'stop7.json')
        require(record['exit_code']==143 and record['complete'] is None and record['excluded']==[98,99,118,119])
        yield from record['prefix']


def result(physical,goal,steps):
    term = physical['process']['terminal']
    w = physical['endpoint']['window'][ATOMS.index(goal)]
    require(term['horizon']==steps and len(w)==10 and all(k in '0123' for k in w))
    touched = bool(term['terminal_contact_steps'])
    strict = not touched and all(int(k)&1 for k in w)
    d = dict(window=w,contact=touched,strict=strict,supported=strict and w.count('3')==10)
    if steps==280:
        d['first_strict'] = term['strict_first']
        require(term['strict'] is strict)
    return d


def stats(rows):
    output = dict(returns=len(rows),ever_strict_before=sum(a['first_strict'] is not None for a,b in rows))
    for name in ('strict','supported'):
        counts = Counter(2*int(a[name])+int(b[name]) for a,b in rows)
        output[name] = dict(neither=counts[0],gained=counts[1],lost=counts[2],retained=counts[3],
                            before=counts[2]+counts[3],after=counts[1]+counts[3])
    return output


def audit():
    report,plan = (get(HERE/name) for name in ('screened.json','plan.json'))
    require(report['roster']==pin(plan)=='71d1ed38cb69be3c8bf88875a9f623e58862459f530d35d879ac3db032e2a933')
    require(report['full_score'] is None and report['pending']==[] and report['withheld']==sorted(OMIT))
    locations = {i:next(HERE.parent.glob(f'codex-{i}-*/')) for i in (177,182,196,197,201)}
    expected = allocation(locations[177])
    original,held = {},{}
    for n,policy in [(177,'tbd'),(182,'molmo')]:
        for d in first_receipts(locations[n],plan['cards'][policy]):
            r = d['result']
            k = (policy,d['ticket']['slot'])
            require(k not in original and d['exclusive_at_end'] is True and r['key']==d['ticket']['key'])
            original[k] = r
    for n in (196,197,201):
        for d in measurements(locations[n]):
            if 'physical' not in d or d['wire'].get('queries'):
                continue
            k = d['ticket']['key']
            require(k not in held)
            held[k] = n,d
    contracts = get(HERE/'handoff.json')['parts']
    secondary = {r['slot'] for s in ('6','7') for r in contracts[s]}
    home = {r['slot'] for r in contracts['8']}
    route = get(HERE/'readback8.json')
    require(route['schema']=='hold-route-readback-v2' and route['shard']==8 and
            route['receiver']==report['routes']['receiver8']=='screened_origin_return' and
            pin(route)==report['routes']['readbacks']['8'] and route['source']==route['destination']==
            '465c2a0355423e18d68c89b18f074f26a69d46f13314a67a0277417c8140b571' and
            route['assigned']['slots']==[r['slot'] for r in contracts['8']] and
            route['complete']==pin(get(HERE/'shard8.json.gz')) and home.isdisjoint(secondary))
    groups = defaultdict(list)
    timers = defaultdict(list)
    starts,seen = set(),set()
    for i,(t,selection) in enumerate(zip(plan['anchors'],expected,strict=True)):
        require((t['scene'],t['init'],t['goal'],t['source'])==selection)
        row = report['ledger'][str(i)]
        if i in OMIT:
            require(set(row)=={'status','receipt'})
            continue
        first = original[t['source'],t['slot']]
        x = first['physical']
        require(pin(x)==row['parent']==first['replay']==t['receipt'] and first['key']==t['parent'] and
                first['goal']==t['goal'])
        n,d = held[row['original_ticket']]
        require(n==(196 if t['prior_hold'] is not None else 197 if t['prior_return'] is not None else 201))
        require(d.get('exclusive_at_end',True) is True and pin(d['physical'])==d['replay']==row['motion'])
        require(t['prefix']==d['prefix']==dict(commands=x['commands_sha256'],states=x['states_sha256'],end=x['end']))
        require(row['motion'] not in seen and t['reset']==plan['anchors'][i^1]['reset'])
        seen.add(row['motion'])
        starts.add(t['reset'])
        a,b = result(x,t['goal'],280),result(d['physical'],t['goal'],560)
        require(row['before']==a and row['after']==b)
        groups['all'].append((a,b))
        for field in ('room','source','initial','goal'):
            groups[field+':'+t[field]].append((a,b))
        groups['pair:'+':'.join(plan['anchors'][j]['initial'] for j in (i&~1,i|1))].append((a,b))
        if t['prior_return'] is None:
            groups['outside_prior_crossover'].append((a,b))
        if n==201:
            require(d['ticket']['slot']==i and d['ticket']['mode']=='hold')
            name = 'screened_origin_return' if i in home else 'screened_secondary' if i in secondary else 'original'
            timers[name].append(d['clock']['full'])
    analysis = report['sensitivity']
    require(len(starts)==analysis['starts']==63 and len(seen)==analysis['returns']==report['verified_returns']==126)
    require(analysis['scores']=={k:stats(v) for k,v in groups.items()})
    clocks = {k:dict(n=len(v),**{f:fsum(r[f] for r in v) for f in
                  ('ticks','complete_calls','sim_s','wall_s','blocked_s')}) for k,v in timers.items()}
    require(analysis['new_clocks']==clocks)
    return pin(report),analysis['scores']['all']


if __name__=='__main__':
    print('201 independent checks:',audit())
