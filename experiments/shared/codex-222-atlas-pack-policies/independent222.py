"""Independently recount completed packing panels from tick streams (Python 3.10+, stdlib only)."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from math import fsum, isclose, isfinite
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PIN = '8a27a5acb9ed571010edb5ca5bfa02bb0102cb234a15bfed2cfbce680c8fbf64'
CHUNKS = {'molmo':10,'tbd':12}
N = 560


def require(ok,message):
    if not ok:
        raise ValueError(message)


def pin(obj):
    return hashlib.sha256(json.dumps(obj,allow_nan=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def read(file):
    def unique(items):
        obj = dict(items)
        require(len(items)==len(obj),'duplicate key')
        return obj
    raw = file.read_bytes()
    return json.loads(gzip.decompress(raw) if file.suffix=='.gz' else raw,object_pairs_hook=unique)


def roster():
    plan = read(HERE/'plan.json')
    require(pin(plan)==PIN,'different packing panel')
    return plan


def window(bits):
    text = ''.join('+' if flag else '-' for flag in bits)
    require(len(text)==N,'wrong horizon')
    j = text.find('+'*10)
    first = j+10 if j>=0 else None
    return first,text.endswith('+'*10),set() if first is None else {i for i in range(first,N) if text[i]=='-'}


def placements(atoms,fingers,targets):
    # A local gap belongs to the object already placed, not to all subsequent contacts.
    order,ends,events = {},0,{}
    for body,key in zip(targets,('ar','br'),strict=True):
        a,t = atoms[key],fingers[body]
        first,end,gaps = window(c=='3' and d=='0' for c,d in zip(a,t,strict=True))
        ends += end
        if first is None:
            continue
        order[key] = first
        predicate = any(a[i] in '02' for i in gaps)
        unsupported = any(a[i] in '01' for i in gaps)
        touch = any(t[i]!='0' for i in gaps)
        events[key] = dict(eligible=1,retained=int(end),lost=int(not end),any_gap=int(bool(gaps)),
            gap_ticks=len(gaps),gap_then_retained=int(bool(gaps) and end),predicate=int(predicate),
            direct_contact=int(unsupported),finger=int(touch),only_contact=int(unsupported and not predicate and not touch))
    if not order:
        return ends,{'none':1}
    if len(set(order.values()))<len(order):
        return ends,{'tie':1}
    leader = min(order,key=order.get)
    return ends,{leader:1,**(events[leader] if order[leader]<N else {'no_followup':1})}


def grips(stream):
    # Count confirmed bilateral runs separated by >=3 ticks without bilateral contact.
    return sum('333' in part for part in re.split('[012]{3,}',stream))


def outcome(scene,physical):
    arena,receiver,a,b = scene.split('--')
    targets = (a+'_1',b+'_1')
    s = physical['streams']
    f,m,c = s['fingers'],s['atoms'],s['collateral']
    other = c['by_body']
    require(len(f)==5 and len(other)==2 and 'plate_1' in other and
            set(f)==set(other)|{*targets,receiver+'_1'} and set(m)=={'ar','ap','br','bp'} and
            all(type(x) is str and re.fullmatch('[0-3]{560}',x) for x in [*m.values(),*f.values()]),'streams')
    contacts = c['contact_ticks']
    require(type(contacts) is int and 0<=contacts<=N and contacts<=sum(v['contact_ticks'] for v in other.values()),
            'contact union')
    for body,v in other.items():
        require(type(v['contact_ticks']) is int and N-f[body].count('0')<=v['contact_ticks']<=contacts and
                all(type(v[k]) in (float,int) and isfinite(v[k]) and v[k]>=0 for k in ('max_mm','max_deg')) and
                v['within_limits'] is (max(v['max_mm'],v['max_deg'])<=10+1e-9),'body impact')
    light = contacts<=2 and all(v['within_limits'] for v in other.values())
    require(c['minimal_effect'] is light,'impact mismatch')
    touch = [set(k for k,col in f.items() if col[i]!='0') for i in range(N)]
    together = [x in '13' and y in '13' for x,y in zip(m['ar'],m['br'],strict=True)]
    first,end,gaps = window(g and not t for g,t in zip(together,touch,strict=True))
    both_free = all(t.isdisjoint(targets) for t in touch[-10:])
    tolerant = all(together[-10:]) and both_free and light
    followed = first is not None and first<=N-20
    count,retention = placements(m,f,targets)
    brush = light and contacts>0
    episodes = [grips(f[k]) for k in targets]
    close = physical['close_segments']
    require(type(close) is list and all(type(k) is int and 3<=k<=N for k in close) and
            all(y-x>=6 for x,y in zip(close,close[1:])),'invalid close segments')
    other_mask = ''.join('0' if t.isdisjoint(other) else '1' for t in touch)
    flags = dict(strict=end,tolerant=tolerant,ever_strict=first is not None,later_strict_gap=bool(gaps),
                 strict_lost_by_end=first is not None and not end,followed=followed,
                 strict20=followed and min(gaps,default=N)>=first+20,other_run3='111' in other_mask,
                 supported_released=count==2,wrong_plate=any(x in '13' for x in m['ap'][-10:]+m['bp'][-10:]),
                 first_pass=tolerant and end and not brush and len(close)==2 and episodes==[1,1],
                 light_contact=brush,extra_close=len(close)>2,regrasp=max(episodes)>1)
    return dict(flags=flags,first=first,targets=count,retention=retention,cell=arena+'--'+receiver)


def receipt(plan,name,index,row):
    j = next(k for k in plan['jobs'] if k['index']==index)
    target = dict(index=index,policy=name,profile=plan['profiles'][name]['profile'],key=j['keys'][name],
                  roster=PIN,proof=pin(j['proof']))
    require(pin(row['ticket'])==pin(target) and row['exclusive_at_end'] is True and
            pin(row['physical'])==row['replay'],'ticket, device or replay')
    out = outcome(j['proof']['scene'],row['physical'])
    online = row['online']
    ticks = list(range(1,N+1,CHUNKS[name]))
    require(online['query_ticks']==ticks,'query schedule')
    for section,stop in [('full',N),('first_strict',out['first'])]:
        clock = online['clock'][section]
        if stop is None:
            require(clock is None,'invented event time')
            continue
        require(clock['ticks']==stop and clock['complete_calls']==sum(i<=stop for i in ticks) and
                clock['inflight_calls']==clock['nonblocking_inflight_s']==0 and
                isclose(clock['sim_s'],stop/20,abs_tol=1e-7) and 0<clock['blocked_s']==clock['request_sum_s']==
                clock['request_union_s']<clock['wall_s'] and
                isclose(clock['wall_s']-clock['sim_s'],clock['wall_minus_sim_s'],abs_tol=1e-9),'clock')
    return dict(out,semantic=j['semantic'],old=j['prior_start'] is not None,device=row['hardware'],clock=online['clock'])


def paired(bits):
    cells = Counter(bits)
    return dict(n=sum(cells.values()),both=cells[True,True],left_only=cells[True,False],
                right_only=cells[False,True],neither=cells[False,False])


def summarize(rows):
    flags = [r['flags'] for r in rows]
    keep = Counter()
    for r in rows:
        keep.update(r['retention'])
    keys = ('ar br tie none no_followup eligible retained lost any_gap gap_then_retained gap_ticks '
            'predicate direct_contact finger only_contact').split()
    return dict(n=len(rows),semantics=len({r['semantic'] for r in rows}),
                strict_semantics=len({r['semantic'] for r in rows if r['flags']['strict']}),
                **{key:sum(f[key] for f in flags) for key in flags[0]},
                first_placement=dict(n=len(rows),**{k:keep[k] for k in keys}),
                strict_vs_tolerant=paired((f['strict'],f['tolerant']) for f in flags),
                targets_at_end=[sum(r['targets']==i for r in rows) for i in range(3)],
                tolerant_with={k:sum(f['tolerant'] and f[k] for f in flags)
                               for k in ('extra_close','regrasp','light_contact')})


def timer(rows,section):
    clocks = [r['clock'][section] for r in rows if r['clock'][section] is not None]
    if not clocks:
        return dict(n=0,totals=None)
    totals = {k:fsum(c[k] for c in clocks) for k in ('sim_s','wall_s','blocked_s','wall_minus_sim_s')}
    totals.update(ticks=sum(c['ticks'] for c in clocks),calls=sum(c['complete_calls'] for c in clocks))
    return dict(n=len(clocks),totals=totals)


def panel(name):
    plan = roster()
    report = read(HERE/f'card_{name}.json')
    require(report['roster']==PIN and report['policy']==name and report['verified']==report['expected']==74
            and report['pending']==[] and report['scores'] is not None,'incomplete published card')
    jobs = [r['index'] for r in plan['jobs'] if r['index'] not in (0,17)]
    measured,bindings = {},{}
    for shard in range(-1,6):
        filename = 'pilot.json' if shard<0 else f'shard{shard}.json.gz'
        rows = read(HERE/(name+'-'+filename))
        bindings[str(shard)] = pin(rows)
        ids = [0,17] if shard<0 else jobs[shard::6]
        for i,row in zip(ids,rows,strict=True):
            require(i not in measured,'repeated start')
            measured[i] = receipt(plan,name,i,row)
    require(len(measured)==74 and bindings==report['bindings'],'panel coverage or provenance')
    rows = list(measured.values())
    scores = report['scores']
    computed = dict(all=summarize(rows),overlap=summarize([r for r in rows if r['old']]),
                    additional=summarize([r for r in rows if not r['old']]),
                    cells={x:summarize([r for r in rows if r['cell']==x]) for x in {r['cell'] for r in rows}},
                    clocks_by_device_class={d:{s:timer([r for r in rows if r['device']==d],s)
                                          for s in ('full','first_strict')} for d in {r['device'] for r in rows}})
    for k,v in computed.items():
        require(pin(v)==pin(scores[k]),'panel mismatch: '+k)
    return pin(report),measured


def compare():
    (lhs,left),(rhs,right) = [panel(k) for k in ('molmo','tbd')]
    require(left.keys()==right.keys(),'different starts')
    summary = dict(schema='atlas-pack-policy-comparison-v1',bindings=[lhs,rhs],left='molmo',right='tbd')
    for field,key in [('strict','strict'),('tolerant','tolerant'),('local','supported_released')]:
        summary[field] = paired((left[i]['flags'][key],right[i]['flags'][key]) for i in left)
    require(pin(summary)==pin(read(HERE/'paired.json')),'paired outcomes')
    return pin(summary)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('name',choices=[*CHUNKS,'paired'])
    name = ap.parse_args().name
    try:
        print(name,compare() if name=='paired' else panel(name)[0])
    except FileNotFoundError:
        ap.error('no score: published card or required receipt absent')
