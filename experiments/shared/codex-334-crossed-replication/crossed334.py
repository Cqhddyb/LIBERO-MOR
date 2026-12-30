"""Two directions on two surfaces. Python 3.10+, no model or simulator."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import random
import re

VERSION = 'crossed-replication-v1'
FIELDS = {'native': ('strict','ever','low_impact','first_pass','low_regrasp'),
          'rua': ('strict','witnessed','low_impact')}
SEED, DRAWS = 33420261231, 10000
SHAPES = ('none','one','one_surface','one_direction','diagonal','three','four')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encode(data):
    return json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def pin(data):
    return sha256(encode(data)).hexdigest()


def load(path):
    def unique(items):
        result = dict(items)
        require(len(result)==len(items),'repeated JSON field')
        return result
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw,object_pairs_hook=unique)


def save(path,data):
    raw = encode(data)+b'\n'
    with path.open('xb') as f:
        if path.suffix=='.gz':
            with gzip.GzipFile(fileobj=f,mode='wb',filename='',mtime=0) as stream:
                stream.write(raw)
        else:
            f.write(raw)


def digest(s):
    return type(s) is str and bool(re.fullmatch('[0-9a-f]{64}',s))


def names(pair):
    return type(pair) is list and len(pair)==2 and all(type(x) is str and x.strip() for x in pair) and pair[0]!=pair[1]


def design(plan,expected):
    require(pin(plan)==expected and set(plan)=={'schema','parent','track','peers','rows'} and
            plan['schema']==VERSION and digest(plan['parent']) and plan['track'] in FIELDS and
            names(plan['peers']) and type(plan['rows']) is list and plan['rows'],'wrong or empty design')
    rows = plan['rows']
    groups, starts, places, words, ids = defaultdict(dict), {}, {}, {}, set()
    for i,r in enumerate(rows):
        require(set(r)=={'objects','surface','task','reset','text','ids'} and names(r['objects']) and
                names(r['ids']) and digest(r['reset']) and all(type(r[k]) is str and r[k].strip()
                for k in ('surface','task')) and type(r['text']) is list and len(r['text'])==2 and
                all(map(digest,r['text'])) and (r['text'][0]==r['text'][1])==(plan['track']=='rua'),
                'invalid two-direction row')
        pair, surface, task, start = tuple(r['objects']),r['surface'],r['task'],r['reset']
        g = (pair,task)
        require(surface not in groups[g] and ids.isdisjoint(r['ids']) and
                words.setdefault(g,r['text'])==r['text'] and
                starts.setdefault((pair,surface),start)==start and places.setdefault(start,(pair,surface))==(pair,surface),
                'repeated row, text drift or aliased start')
        ids.update(r['ids'])
        groups[g][surface] = i
    # Keep singleton groups on the original denominator. Each paired row contributes two cells.
    blocks = [(g[0],a,b) for g,u in sorted(groups.items()) for a,b in combinations([u[s] for s in sorted(u)],2)]
    uses = Counter(i for _,a,b in blocks for i in (a,b))
    histogram = Counter(uses[i] for i in range(len(rows)))
    report = dict(positions=len(ids),resets=len(places),object_pairs=len({g[0] for g in groups}),
                  surfaces=dict(sorted(Counter(r['surface'] for r in rows).items())),
                  two_direction_rows=len(rows),tasks=len(groups),singleton_tasks=sum(len(v)==1 for v in groups.values()),
                  rectangles=len(blocks),paired_positions=len(uses)*2,paired_clusters=len({k for k,_,_ in blocks}),
                  max_reuse=max(uses.values(),default=0),positions_by_reuse={str(k):2*v for k,v in sorted(histogram.items())},
                  ordered_rows_sha256=pin(blocks))
    return blocks, report


def validate(plan,events,seal):
    track = plan['track']
    fields = FIELDS[track]
    require(pin(events)==seal and set(events)=={'plan','sources','peers','required'} and events['plan']==pin(plan)
            and set(events['peers'])==set(events['sources'])==set(plan['peers']) and
            all(map(digest,events['sources'].values())) and len(set(events['sources'].values()))==2,'wrong ledger')
    ids = {k for r in plan['rows'] for k in r['ids']}
    for records in events['peers'].values():
        require(type(records) is dict and set(records)==ids, 'missing, extra or unpaired response')
        for z in records.values():
            require(all(type(z[k]) is bool for k in fields),'missing or unknown outcome')
            if track=='native':
                require(set(z)==set(fields) and (not z['strict'] or z['ever']) and
                        (not z['low_regrasp'] or z['low_impact']) and (not z['first_pass'] or
                        (z['strict'] and z['low_impact'] and not z['low_regrasp'])), 'inconsistent native events')
            else:
                require(set(z)==set(fields)|{'retry','route_ok','valid'} and type(z['valid']) is bool and
                        type(z['route_ok']) is bool and (z['retry'] is None or type(z['retry']) is bool) and
                        (z['valid'] or not any(z[k] for k in (*fields,'route_ok'))) and
                        (not z['valid'] or z['retry'] is not None) and (not z['witnessed'] or z['strict']),
                        'inconsistent decision or execution')
    req = events['required']
    if track=='native':
        require(req is None,'no physical switch labels on native tasks')
    else:
        require(type(req) is list and len(req)==len(plan['rows']) and all(set(x)==set(fields) and
                all(v is None or (type(v) is int and v in (0,1)) for v in x.values()) for x in req),
                'expected the ready column or null for each endpoint')


def shape(bits):
    require(len(bits)==4 and all(type(x) is bool for x in bits),'four binary cells required')
    a,b,c,d = bits
    n = sum(bits)
    if n==2:
        return 'one_surface' if a==b else 'one_direction' if a==c else 'diagonal'
    return {0:'none',1:'one',3:'three',4:'four'}[n]


def fraction(k,n):
    return dict(yes=k,n=n,rate=k/n if n else None)


def shapes(masks):
    n = len(masks)
    hist = Counter(''.join('1' if x else '0' for x in m) for m in masks)
    bins = Counter(map(shape,masks))
    horizontal = sum(a*b+c*d for a,b,c,d in masks)
    vertical = sum(a*c+b*d for a,b,c,d in masks)
    return dict(patterns={format(i,'04b'):hist[format(i,'04b')] for i in range(16)},
                shapes={k:bins[k] for k in SHAPES},both_directions=fraction(horizontal,n*2),
                same_direction_across_surfaces=fraction(vertical,n*2),any=fraction(n-bins['none'],n),
                all_four=fraction(bins['four'],n))


def paired(left,right):
    require(len(left)==len(right),'unmatched rectangles')
    counts = Counter(zip(left,right))
    return dict(both=counts[True,True],left_only=counts[True,False],right_only=counts[False,True],
                neither=counts[False,False],n=len(left))


def interval(clusters):
    """First average within each ordered object pair, then sample the pairs jointly."""
    keys = sorted(clusters)
    n = len(keys)
    names = ('left','right','right_minus_left')
    exact = []
    for k in keys:
        trials = clusters[k]
        a,b = (Fraction(sum(z[i] for z in trials),len(trials)) for i in range(2))
        exact.append((a,b,b-a))
    result = dict(clusters=n,draws=0,seed=SEED,mean=None,percentile95=None)
    if not n:
        return result
    result['mean'] = {k:float(sum(v)/n) for k,v in zip(names,zip(*exact),strict=True)}
    if n>=5:
        # A common denominator keeps tied draws exactly equal on different interpreters.
        from math import lcm
        l = lcm(*(x.denominator for line in exact for x in line))
        ints = [(int(a*l),int(b*l)) for a,b,_ in exact]
        rng = random.Random(SEED)
        draws = [[],[],[]]
        for _ in range(DRAWS):
            left = right = 0
            for _ in range(n):
                a,b = ints[rng.randrange(n)]
                left += a
                right += b
            for arr,value in zip(draws,(left,right,right-left),strict=True):
                arr.append(value)
        result['draws'] = DRAWS
        result['percentile95'] = {}
        for k,arr in zip(names,draws,strict=True):
            arr.sort()
            result['percentile95'][k] = [arr[(DRAWS*p-1)//40]/(l*n) for p in (1,39)]
    return result


def switches(rows,blocks,events,m):
    """Controls specify the ready column, not the participant's actual decision."""
    ready = {i:ref[m] for i,ref in enumerate(events['required']) if ref[m] is not None}
    both = [(i,j) for _,i,j in blocks if i in ready and j in ready]
    table = {}
    for name,participant in events['peers'].items():
        checks = {}
        for i,c in ready.items():
            x,y = (participant[rows[i]['ids'][j]] for j in (c,1-c))
            choices = x['retry'] is False and y['retry'] is True
            routes = x['route_ok'] and y['route_ok']
            done = x[m] and y[m]
            require(not routes or choices==done, 'on-route outcomes contradict fixed controls')
            checks[i] = dict(choices=choices,routes=routes,both=done,all=choices and routes and done)
        table[name] = {key:fraction(sum(checks[i][key] and checks[j][key] for i,j in both),len(both))
                       for key in ('choices','routes','both','all')}
    return dict(required_rows=len(ready),required_on_both=len(both),
                required_on_one=sum((i in ready)!=(j in ready) for _,i,j in blocks),peers=table)


def score(plan,events,expected,seal):
    blocks,coverage = design(plan,expected)
    validate(plan,events,seal)
    rows = plan['rows']
    report = dict(plan=expected,ledger=seal,track=plan['track'],peers=plan['peers'],design=coverage,metrics={})
    for m in FIELDS[plan['track']]:
        passes,by_peer = [],{}
        for who in plan['peers']:
            stream = events['peers'][who]
            flags = [tuple(stream[k][m] for k in r['ids']) for r in rows]
            masks = [flags[i]+flags[j] for _,i,j in blocks]
            by_peer[who] = dict(original=fraction(sum(map(sum,flags)),2*len(rows)),
                                complete_rows=fraction(sum(map(all,flags)),len(rows)),**shapes(masks))
            passes.append(list(map(all,masks)))
        clusters = defaultdict(list)
        for (pair,_,_),a,b in zip(blocks,*passes,strict=True):
            clusters[pair].append((a,b))
        report['metrics'][m] = dict(by_peer=by_peer,matched=paired(*passes),equal_object_pair=interval(clusters),
                                   switch=switches(rows,blocks,events,m) if plan['track']=='rua' else None)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('plan',type=Path)
    cli.add_argument('ledger',type=Path)
    cli.add_argument('--pin',required=True)
    cli.add_argument('--seal',required=True)
    options = cli.add_mutually_exclusive_group(required=True)
    options.add_argument('--write',type=Path)
    options.add_argument('--verify',type=Path)
    args = cli.parse_args()
    out = score(load(args.plan),load(args.ledger),args.pin,args.seal)
    if args.write:
        save(args.write,out)
    else:
        require(pin(load(args.verify))==pin(out),'report mismatch')
    print(out['track'],pin(out),out['design']['rectangles'],'rectangles')
    for who,s in out['metrics']['strict']['by_peer'].items():
        print(who,'original',s['original'],'shapes',s['shapes'])


if __name__=='__main__':
    main()
