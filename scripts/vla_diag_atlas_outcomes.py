"""Coverage of verified Atlas placements. No simulator, authentication or online Pace."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re

SCHEMA = 'atlas-outcome-plan-v1'
TAGS = ('first_pass','with_extra_close','with_regrasp','with_light_contact')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def pin(value):
    return sha256(encode(value)).hexdigest()


def read(path):
    def unique(pairs):
        doc = dict(pairs)
        require(len(doc)==len(pairs),'repeated JSON field')
        return doc
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw,object_pairs_hook=unique)


def digest(s):
    return type(s) is str and re.fullmatch('[a-f0-9]{64}',s) is not None


def kind(r):
    atoms = r['predicates']
    if len(atoms)==1:
        return 'single'
    return 'shared' if atoms[0][2]==atoms[1][2] else 'split'


def budget(r):
    return 280*len(r['predicates'])


def key(r,peer):
    protocol = 'atlas-transfer-lockstep-v1' if budget(r)==280 else 'atlas-dual-lockstep-v1'
    return pin(dict(protocol=protocol,bddl=r['bddl_sha256'],start=r['start_id'],seed=r['seed'],
                    condition='clean',prompt=r['prompt'],**peer['identity'],budget=budget(r),control_hz=20))


def index(plan,expected):
    require(pin(plan)==expected and set(plan)=={'schema','ledger','hz','requests','peers'}
            and plan['schema']==SCHEMA and digest(plan['ledger']) and plan['hz']==20
            and type(plan['requests']) is list and plan['requests'] and type(plan['peers']) is dict
            and 1<=len(plan['peers'])<=12,'unbound or empty design')
    for p,peer in plan['peers'].items():
        who = peer['identity']
        require(re.fullmatch('[A-Za-z0-9_-]{1,40}',p) and set(peer)=={'block','identity'} and
                type(peer['block']) is int and 0<peer['block']<=280 and set(who)=={'policy','adapter','reset_seed'}
                and re.fullmatch('[a-f0-9]{40}([a-f0-9]{24})?',who['policy']) and digest(who['adapter'])
                and type(who['reset_seed']) is int and 0<=who['reset_seed']<2**32,'bad policy')
    tasks,starts,lookup = set(),{},{}
    for r in plan['requests']:
        rid,goal,ws,start = (r[k] for k in ('request_id','semantic_id','arena','start_id'))
        atoms = r['predicates']
        require(set(r)=={'request_id','scene_id','arena','start_id','seed','physical_sha256','bddl_sha256',
                         'semantic_id','predicates','prompt','source'} and
                all(type(r[k]) is str and r[k] for k in ('request_id','scene_id','arena','start_id','source','prompt'))
                and type(r['seed']) is int and digest(r['bddl_sha256']) and digest(r['physical_sha256'])
                and type(atoms) is list and len(atoms) in (1,2) and all(type(a) is list and len(a)==3 and
                    a[0] in ('in','on') and all(type(t) is str and t for t in a) for a in atoms)
                and len({a[1] for a in atoms})==len(atoms) and pin(sorted(atoms))==goal,'bad grounding')
        spec = (ws,r['scene_id'],r['physical_sha256'],r['seed'])
        require(starts.setdefault(start,spec)==spec and (spec,goal) not in tasks and rid not in lookup,
                'duplicate or inconsistent request')
        tasks.add((spec,goal)); lookup[rid] = r
    require(len({key(r,p) for r in lookup.values() for p in plan['peers'].values()})==len(lookup)*len(plan['peers']),
            'repeated trial key')
    return lookup


def timing(c,stop,block):
    require(type(c) is dict and set(c)=={'ticks','calls','wall_ns','blocked_ns'} and
            all(type(v) is int for v in c.values()) and c['ticks']==stop and
            c['calls']==(stop+block-1)//block and 0<c['blocked_ns']<=c['wall_ns'],'invalid lockstep time')


def check(r,p,e):
    n = budget(r)
    require(set(e)=={'request','key','raw','reset','replay','strict','tolerant','other_run3','strict20',
                     'quality','full','first'} and all(digest(e[k]) for k in ('raw','reset','replay')) and
            e['request']==r['request_id'] and e['key']==key(r,p) and
            all(type(e[k]) is bool for k in ('strict','tolerant','other_run3')),'wrong receipt or endpoint')
    require(not (e['tolerant'] and e['other_run3']),'inconsistent contact budget')
    q = e['quality']
    if n==280:
        require(type(q) is dict and set(q)==set(TAGS) and all(type(x) is bool for x in q.values()) and
                (not any(q.values()) or e['tolerant']) and (not q['first_pass'] or
                (e['strict'] and sum(q.values())==1)),'bad single-placement tags')
    else:
        require(q is None,'no cross-protocol first-pass estimate')
    c,f = e['full'],e['first']
    timing(c,n,p['block'])
    if f is None:
        require(e['strict20'] is None and not e['strict'],'outcome without confirmation')
        return
    t = f['ticks']
    require(type(t) is int and 10<=t<=n,'invalid first confirmation')
    timing(f,t,p['block'])
    require(f['blocked_ns']<=c['blocked_ns'] and f['wall_ns']-f['blocked_ns']<=c['wall_ns']-c['blocked_ns']
            and (f==c and e['strict'] if t==n else f['wall_ns']<c['wall_ns']),'clock or endpoint contradiction')
    require(type(e['strict20']) is bool if t+20<=n else e['strict20'] is None,'wrong follow-up denominator')
    require(not (e['strict20'] and t+20==n and not e['strict']),'lost at end of verified hold')


def bind(plan,expected,log):
    requests = index(plan,expected)
    require(set(log)=={'plan','observations'} and log['plan']==expected and
            log['observations'].keys()==plan['peers'].keys(),'unregistered panel')
    data,raw,resets,starts = {},set(),{},{}
    for name,peer in plan['peers'].items():
        values = data[name] = {}
        events = log['observations'][name]
        require(type(events) is list and len(events)==len(requests),'partial panel')
        for e in events:
            rid = e['request']
            require(rid in requests and rid not in values and e['raw'] not in raw,'unknown or duplicate receipt')
            check(requests[rid],peer,e)
            start = requests[rid]['start_id']
            require(resets.setdefault(start,e['reset'])==e['reset'] and
                    starts.setdefault(e['reset'],start)==start,'different or aliased reset or cameras')
            values[rid] = e
            raw.add(e['raw'])
    return requests,data


def rate(k,n):
    return dict(yes=k,n=n,rate=k/n if n else None)


def cells(pairs):
    c = Counter(pairs)
    return dict(both=c[True,True],left_only=c[True,False],right_only=c[False,True],neither=c[False,False])


def times(spans):
    active = [x for x in spans if x is not None]
    if not active:
        return None
    totals = {k:sum(c[k] for c in active) for k in active[0]}
    sim = totals['ticks']*50_000_000
    return dict(episodes=len(active),**totals,sim_ns=sim,wall_minus_sim_ns=totals['wall_ns']-sim)


def process(rows,single):
    ever = [r for r in rows if r['first'] is not None]
    followed = [r for r in ever if r['strict20'] is not None]
    held = [r for r in followed if r['strict20']]
    tolerant = [r for r in rows if r['tolerant']]
    def lost(group):
        return rate(sum(not r['strict'] for r in group),len(group))
    return dict(requests=len(rows),strict=rate(sum(r['strict'] for r in rows),len(rows)),
                tolerant=rate(len(tolerant),len(rows)),other_run3=rate(sum(r['other_run3'] for r in rows),len(rows)),
                strict_vs_tolerant=cells((r['strict'],r['tolerant']) for r in rows),
                tolerant_tags=({k:sum(r['quality'][k] for r in tolerant) for k in TAGS} if single else None),
                ever_strict=rate(len(ever),len(rows)),lost_by_end=lost(ever),strict20=rate(len(held),len(followed)),
                insufficient_followup=len(ever)-len(followed),lost_after_strict20=lost(held),
                full=times(r['full'] for r in rows),first=times(r['first'] for r in rows))


def groups(rows):
    out = defaultdict(lambda:defaultdict(list))
    for r in rows:
        out[r['semantic_id']][r['arena']].append(r['request_id'])
    return out


def breadth(goals,peer,measure):
    """Average within a surface before averaging surfaces within each meaning."""
    outcomes,balanced = [],[]
    for surfaces in goals.values():
        values = [Fraction(sum(peer[k][measure] for k in ids),len(ids)) for ids in surfaces.values()]
        outcomes.append(values)
        balanced.append(sum(values)/len(values))
    repeat = [v for v in outcomes if len(v)>=2]
    balanced = sum(balanced)/len(balanced)
    return dict(equal_meaning_surface_rate=float(balanced),exact=[balanced.numerator,balanced.denominator],
                any_request=rate(sum(any(v) for v in outcomes),len(outcomes)),
                repeat_any=rate(sum(any(v) for v in repeat),len(repeat)),
                repeat_each_surface=rate(sum(all(v) for v in repeat),len(repeat)),
                repeat_every_request=rate(sum(min(v)==1 for v in repeat),len(repeat)))


def joint(goals,a,b,measure):
    """Partition joint coverage by the most specific shared success, not by count alone."""
    def strongest(surfaces):
        left,right = ({k for ids in surfaces.values() for k in ids if peer[k][measure]} for peer in (a,b))
        if left & right:
            return 'same_request'
        if any(left.intersection(ids) and right.intersection(ids) for ids in surfaces.values()):
            return 'same_surface_different_requests'
        if left and right:
            return 'different_surfaces'
        return 'left_only' if left else 'right_only' if right else 'neither'
    bins = Counter(strongest(g) for g in goals.values())
    return {k:bins[k] for k in ('same_request','same_surface_different_requests','different_surfaces',
                                'left_only','right_only','neither')}


def report(rows,data):
    goals = groups(rows)
    keys = [r['request_id'] for r in rows]
    budget_set = {budget(r) for r in rows}
    require(len(budget_set)==1,'do not pool different budgets')
    labels = ('strict','tolerant')
    by_peer = {}
    for p,peer in data.items():
        by_peer[p] = dict(process=process([peer[k] for k in keys],budget_set=={280}),
                          coverage={m:breadth(goals,peer,m) for m in labels})
    paired = []
    for a,b in combinations(sorted(data),2):
        left,right = data[a],data[b]
        paired.append(dict(left=a,right=b,requests={m:cells((left[k][m],right[k][m]) for k in keys) for m in labels},
                           meanings={m:joint(goals,left,right,m) for m in labels}))
    return dict(requests=len(keys),starts=len({r['start_id'] for r in rows}),meanings=len(goals),
                surfaces=len({r['arena'] for r in rows}),by_peer=by_peer,paired=paired)


def by_goal(plan,expected,log):
    """Expose opportunity counts so one hit on a surface is not called universal success."""
    requests,data = bind(plan,expected,log)
    table = []
    for g,surfaces in sorted(groups(requests.values()).items()):
        r = requests[next(iter(surfaces.values()))[0]]
        detail = {}
        for w,keys in sorted(surfaces.items()):
            detail[w] = dict(requests=len(keys),peers={p:dict(
                strict=sum(peer[k]['strict'] for k in keys),tolerant=sum(peer[k]['tolerant'] for k in keys),
                first_confirmed=sum(peer[k]['first'] is not None for k in keys)) for p,peer in data.items()})
        table.append(dict(semantic_id=g,kind=kind(r),goal=r['predicates'],surfaces=detail))
    return dict(plan=expected,observations=pin(log),meanings=table)


def score(plan,expected,log):
    requests,data = bind(plan,expected,log)
    tables = {}
    for label in ('single','dual','split','shared'):
        selected = [r for r in requests.values() if kind(r)==label or (label=='dual' and budget(r)==560)]
        if not selected:
            continue
        tab = report(selected,data)
        if label in ('single','dual'):
            tab['by_surface'] = {w:report([r for r in selected if r['arena']==w],data)
                                 for w in sorted({r['arena'] for r in selected})}
        tables[label] = tab
    return dict(schema='atlas-outcome-card-v1',roster=expected,observations=pin(log),
                pace=False,training_exposure=None,**tables)


def display(card):
    for label in ('single','dual','split','shared'):
        if label not in card:
            continue
        for name,value in card[label]['by_peer'].items():
            def fmt(r):
                return f"{r['yes']}/{r['n']}" if r['n'] else 'NA'
            p,c = value['process'],value['coverage']['strict']
            print(label,name,'| strict',fmt(p['strict']),'| tolerant',fmt(p['tolerant']),
                  '| confirmed then lost',fmt(p['lost_by_end']),'| any goal hit',fmt(c['any_request']),
                  '| hit on each tested surface (repeated goals)',fmt(c['repeat_each_surface']))


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('plan',type=Path)
    ap.add_argument('log',type=Path)
    ap.add_argument('--pin',required=True,help='independently fixed SHA-256 of canonical plan JSON')
    ap.add_argument('--check',type=Path)
    ap.add_argument('--out',type=Path)
    ap.add_argument('--goals',type=Path,help='new JSON file with per-meaning surface denominators')
    args = ap.parse_args()
    plan,log = read(args.plan),read(args.log)
    card = score(plan,args.pin,log)
    if args.check:
        require(encode(card)==encode(read(args.check)),'changed card')
    if args.out:
        with args.out.open('xb') as f:
            f.write(encode(card)+b'\n')
    if args.goals:
        with args.goals.open('xb') as f:
            f.write(encode(by_goal(plan,args.pin,log))+b'\n')
    display(card)
    print('card',pin(card))
