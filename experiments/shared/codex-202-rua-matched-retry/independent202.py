"""Second reader for bound retries. Do not score an unfinished panel or consult upper decisions."""
import argparse
from collections import Counter,defaultdict
from fractions import Fraction
from functools import lru_cache
from math import isclose
from pathlib import Path
from random import Random
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-201-rua-outcome-blind-holds'))
import independent201 as old
from independent201 import get,pin,require

PLAN = '45140165a043b54ac96c944f6e00f510a29dcd8a5605ec2e301b6734fd878bb1'


@lru_cache(None)
def inventory():
    s = get(HERE/'plan.json')
    origins = get(old.HERE/'plan.json')['anchors']
    holds = get(old.HERE/'screened.json')
    require(pin(s)==PLAN and pin(holds)==s['screen'] and s['withheld']==holds['withheld']==sorted(old.OMIT))
    tasks = {}
    for j in s['jobs']:
        i,arm = j['index'],j['controller']
        row,anchor,mate = holds['ledger'][str(i)],origins[i],origins[i^1]
        require(i not in old.OMIT and arm in ('a','b') and (i,arm) not in tasks and
                anchor['reset']==mate['reset'] and anchor['goal']==mate['goal'] and
                anchor['source']==('tbd','molmo')[i%2] and anchor['prior_return']==j['reuse'] and
                (j['reuse'] is None)==(mate['prior_return'] is None) and j['branch']=='retry' and
                j['hold']==row['motion'] and j['parent']==row['parent']==anchor['receipt'] and
                row['rgb']==j['rgb'] and row['first_input']==j['first_input'])
        tasks[i,arm] = j
    require(len(tasks)==len({j['key'] for j in tasks.values()})==252)
    return tasks,origins,holds


def history():
    first = HERE.parent/'codex-199-rua-crossover-retry'
    second = HERE.parent/'codex-197-rua-reoffer-at-return'
    a,b = get(first/'card.json'),get(second/'screened.json')
    require(pin(a)==get(HERE/'plan.json')['prior'] and pin(b)==a['previous'])
    tasks = inventory()[0]
    records = {}
    for arm,folder,card in [('a',first,a),('b',second,b)]:
        selection = {(j['reuse'] if arm=='a' else 2*j['reuse']+1):k for k,j in tasks.items()
                     if k[1]==arm and j['reuse'] is not None}
        for r in old.measurements(folder):
            slot = r['ticket']['slot']
            if slot not in selection:
                continue
            key = selection[slot]
            entry = card['ledger'][str(slot)]
            require(key not in records and (entry if arm=='a' else entry['motion'])==r['replay'])
            require(r['ticket']['roster']==(a['roster'] if arm=='a' else b['registration']))
            records[key] = r
    require(len(records)==24)
    return records


def check(key,r):
    tasks,origins,_ = inventory()
    job = tasks[key]
    i,arm = key
    t = origins[i]
    if job['reuse'] is None:
        require(r['ticket']==dict(roster=PLAN,key=job['key'],slot=2*i+int(arm=='b')))
    w,x,c = r['wire'],r['physical'],r['clock']['full']
    require(r['ticket']['key']==job['key'] and r['prefix']==t['prefix'] and r['rgb']==job['rgb'] and
            r['exclusive_at_end'] is True and pin(x)==r['replay'] and x['actuation'] is None and
            w['prefix']==t['prefix']['commands'] and w['commands']==x['commands_sha256'] and
            w['acknowledged']==560 and w['direct']==0 and type(w['elapsed_ns']) is int and
            0<w['elapsed_ns']<180_000_000_000)
    n = 12 if arm=='a' else 10
    queries = w['queries']
    require(len(queries)==(24 if arm=='a' else 28) and w['grants']==28+len(queries) and
            queries[0]['input']==job['first_input'])
    ticks = 280
    for q in queries:
        width = min(n,560-ticks)
        require(type(q['frame']) is int and q['frame']==ticks and q['output']==q['applied'] and
                all(re.fullmatch('[a-f0-9]{64}',q[f]) for f in ('input','output')))
        if arm=='a':
            require(q['size']==width and re.fullmatch('[a-f0-9]{64}',q['native']) and
                    (q['native']==q['output'])==(width==12))
        else:
            require('native' not in q and 'size' not in q)
        ticks+=width
    require(ticks==c['ticks']==560 and c['complete_calls']==len(queries) and c['inflight_calls']==0 and
            isclose(c['sim_s'],28,abs_tol=1e-7) and 0<c['blocked_s']==c['request_sum_s']==c['request_union_s']
            <min(w['elapsed_ns']*1e-9,c['wall_s']) and isclose(c['wall_minus_sim_s'],c['wall_s']-c['sim_s'],abs_tol=1e-9))
    window = old.result(x,t['goal'],560)
    require(window['strict'] is x['process']['terminal']['strict'])
    return dict(strict=window['strict'],supported=window['supported'],calls=len(queries))


def assignment():
    tasks = inventory()[0]
    starts = sorted({i//2 for (i,arm),j in tasks.items() if j['reuse'] is None})
    require(len(starts)==57 and starts[0]==0)
    groups = defaultdict(list)
    for k,s in enumerate(starts):
        for arm in ('a','b'):
            group = (k-1)%12 if k else -1
            groups[arm,group].extend([(2*s,arm),(2*s+1,arm)])
    require(len(groups)==26 and {k for values in groups.values() for k in values}==
            {k for k,j in tasks.items() if j['reuse'] is None})
    return groups


def difference(deltas):
    n = len(deltas)
    interval = None
    if n>1:
        ordered = sorted(deltas)
        rand = Random(202)
        # Same seeded uniform draws and nearest ranks, without using the primary bootstrap code.
        values = Counter(sum(ordered[int(rand.random()*n)] for _ in range(n)) for _ in range(10000))
        interval = []
        acc = 0
        for delta,count in sorted(values.items()):
            interval.extend(100*delta/(2*n) for rank in (250,9750) if acc<rank<=acc+count)
            acc+=count
    return dict(starts=n,returns=2*n,delta_successes=sum(deltas),switch_minus_same_pp=100*sum(deltas)/(2*n),
                starts_by_delta={str(k):deltas.count(k) for k in range(-2,3)},interval95_pp=interval,
                bootstrap=dict(unit='start',seed=202,draws=10000 if n>1 else 0,percentile='nearest_rank'))


def verify_group(ids,table,ref):
    n = len(ids)
    require(ref['returns']==n)
    for metric in ('strict','supported'):
        data = ref[metric]
        def select(i,mode):
            if mode in ('hold','a','b'):
                return mode
            return 'ab'[(i%2)^int(mode=='switch')]
        def yes(i,mode):
            return table[i][select(i,mode)][metric]
        bits = Counter(4*yes(i,'hold')+2*yes(i,'same')+yes(i,'switch') for i in ids)
        require(data['hold_same_switch']=={format(z,'03b'):bits[z] for z in range(8)} and
                data['oracle']==n-bits[0] and data['disagreements']==n-bits[0]-bits[7])
        held = {i for i in ids if yes(i,'hold')}
        for mode in ('hold','a','b','same','switch'):
            chosen = {i for i in ids if yes(i,mode)}
            arms = [select(i,mode) for i in ids]
            allocation = {k:arms.count(k) for k in ('hold','a','b')}
            expected = Fraction(sum(sum(yes(i,k) for i in ids)*allocation[k] for k in allocation),n)
            require(data['policies'][mode]==dict(successes=len(chosen),gains=len(chosen-held),losses=len(held-chosen),
                skill_calls=arms.count('a')*24+arms.count('b')*28,on_disagreements=len(chosen)-bits[7],
                allocation=allocation,same_allocation_uniform=dict(numerator=expected.numerator,denominator=expected.denominator)))
        if all(i^1 in ids for i in ids):
            diff = [sum(yes(j,'switch')-yes(j,'same') for j in (i,i+1)) for i in ids if not i%2]
            require(data['paired']==difference(diff))
        else:
            require('paired' not in data)


def complete(records,table,bindings):
    tasks,anchors,prior = inventory()
    doc = get(HERE/'screened.json')
    require(records.keys()==tasks.keys() and doc['bindings']==bindings and not doc['pending'] and
            doc['new_receipts']==228 and doc['full_score'] is None and doc['roster']==PLAN and
            doc['withheld']==sorted(old.OMIT) and doc['screen']==old.audit()[0]==pin(prior))
    analysis = doc['sensitivity']
    groups = defaultdict(list)
    for i,r in table.items():
        a = anchors[i]
        r['source'] = 'ab'[i%2]
        h = prior['ledger'][str(i)]['after']
        r['hold'] = dict(strict=h['strict'],supported=h['supported'],calls=0)
        require(analysis['by_return'][a['receipt']]==r)
        for arm in 'ab':
            hit = records[i,arm]
            require(doc['ledger'][str(i)][arm]==dict(original=hit['ticket']['key'],motion=hit['replay'],receipt=pin(hit)))
        groups['all'].append(i)
        for field in ('room','source','initial','goal'):
            groups[field+':'+a[field]].append(i)
        groups['pair:'+':'.join(anchors[j]['initial'] for j in (i&~1,i|1))].append(i)
        if a['prior_return'] is None:
            groups['outside_prior_crossover'].append(i)
    require(len(table)==analysis['returns']==126 and analysis['starts']==63 and groups.keys()==analysis['scores'].keys())
    for name,ids in groups.items():
        verify_group(ids,table,analysis['scores'][name])
    return pin(doc)


def audit(pilot=None):
    records = history()
    bindings = {}
    if pilot:
        first = get(HERE/'pilot.json')
        require(set(first)=={'a','b'} and pin(first)==pilot)
        expected = set()
        for (arm,s),keys in assignment().items():
            f = HERE/f'{arm}{s}.json.gz'
            if s>=0:
                expected.add(f)
                if not f.exists():
                    continue
            rows = first[arm] if s<0 else get(f)
            bindings[f'{arm}:{s}'] = pin(rows)
            for k,r in zip(keys,rows,strict=True):
                require(k not in records)
                records[k] = r
        require(set(HERE.glob('*.json.gz'))<=expected)
    table = defaultdict(dict)
    for key,r in records.items():
        table[key[0]][key[1]] = check(key,r)
    require(len({r['replay'] for r in records.values()})==len(records))
    # No partial rates or individual outcomes, including at the pilot.
    result = complete(records,table,bindings) if len(records)==252 else None
    return dict(archived=24,new=len(records)-24,missing=252-len(records),verified_sensitivity=result)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pilot',help='joint digest; omit to check archived controls only')
    print(audit(p.parse_args().pilot))
