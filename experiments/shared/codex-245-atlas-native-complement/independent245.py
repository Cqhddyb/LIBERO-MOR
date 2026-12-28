"""Offline receipt verifier for one *complete paired* Atlas-245 pilot or shard.

No project imports, model, simulator, physical tape, image or device lookup. The
output commits to recomputed events; it does not release partial model scores.
"""
import argparse
import gzip
import hashlib
import json
from math import isclose, isfinite
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PLAN = 'ebf728d7b3e16e53f80accfc3baf739f2aa0150e82849cdcba707c428430c821'
DEVICE = '6671380cb748a91ec002586db35bbf89da98450c7700837bee822475287d685d'
BLOCKS = {'molmo':10,'tbd':12}
N = 560


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def pin(obj):
    data = json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def digest(s):
    return type(s) is str and re.fullmatch('[0-9a-f]{64}',s) is not None


def read(path):
    def parse(items):
        obj = dict(items)
        require(len(obj)==len(items),'repeated field')
        return obj
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix=='.gz' else raw,object_pairs_hook=parse)


def indices(shard):
    require(type(shard) is int and -1<=shard<=15,'unknown shard')
    if shard==-1:
        return [0,1,84,85]
    starts = [n for n in range(95) if n not in (0,42)]
    return [2*k+d for pos,k in enumerate(starts) if pos%16==shard for d in (0,1)]


def bodies(ref):
    tag,loc,a,b = ref['scene'].split('--')
    if ref['layer']=='sorting':
        require((tag,loc)==('two-bins',ref['arena']),'bad sorting scene')
        receivers = ['wooden_tray','basket']
    else:
        require(ref['layer']=='low' and tag==ref['arena'] and loc in ('wooden_tray','basket'),'bad plate scene')
        receivers = ['plate',loc]
    names = [s+'_1' for s in [a,b,*receivers,'white_yellow_mug']]
    require(ref['receivers']==receivers and len(set(names))==5,'incorrect destination or objects')
    return names


def roster():
    doc = read(HERE/'plan.json')
    require(pin(doc)==PLAN and len(doc['rows'])==190,'unregistered inputs')
    for i,ref in enumerate(doc['rows']):
        bodies(ref)
        require(ref['goal']==('ap-br','ar-bp')[i%2] and ref['layer']==('low' if i<84 else 'sorting') and
                ref['start']==doc['rows'][i^1]['start'] and ref['request']==ref['start']+'--'+ref['goal'],
                'wrong paired request')
    require(len({row['keys'][k] for row in doc['rows'] for k in BLOCKS})==380,'repeated key')
    return doc


def confirm(flags):
    streak,first = 0,None
    for t,flag in enumerate(flags,1):
        streak = streak+1 if flag else 0
        if streak==10 and first is None:
            first = t
    return first,streak>=10


def outcome(ref,streams):
    names = bodies(ref)
    a,b,_,_,other = names
    wanted = ref['goal'].split('-')
    require(set(streams)=={'fingers','atoms','collateral'},'unexpected streams')
    hands,places,impact = (streams[k] for k in ('fingers','atoms','collateral'))
    require(set(hands)==set(names) and set(places)=={'ap','ar','bp','br'} and all(
            type(col) is str and re.fullmatch('[0-3]{560}',col) for col in (*hands.values(),*places.values())),
            'missing, extra or corrupt event columns')
    require(set(impact)=={'by_body','minimal_effect','contact_ticks'} and set(impact['by_body'])=={other},
            'unexpected bystander')
    item = impact['by_body'][other]
    contacts = impact['contact_ticks']
    require(set(item)=={'max_mm','max_deg','contact_ticks','within_limits'} and
            type(contacts) is type(item['contact_ticks']) is int and
            N-hands[other].count('0')<=contacts==item['contact_ticks']<=N and
            all(type(item[k]) in (int,float) and isfinite(item[k]) and item[k]>=0 for k in ('max_mm','max_deg'))
            and item['max_deg']<=180,'inconsistent bystander motion or contacts')
    small = max(item['max_mm'],item['max_deg'])<=10+1e-9
    light = small and contacts<=2
    require(impact['minimal_effect'] is light and item['within_limits'] is small,'changed bystander verdict')
    simultaneous = [all(int(places[k][i])&1 for k in wanted) for i in range(N)]
    strict = [ok and not any(int(col[i]) for col in hands.values()) for i,ok in enumerate(simultaneous)]
    first,end = confirm(strict)
    followed = first is not None and first<=N-20
    free = all(hands[k][-10:]=='0'*10 for k in (a,b))
    local = [confirm(places[k][i]=='3' and hands[obj][i]=='0' for i in range(N))
             for k,obj in zip(wanted,(a,b),strict=True)]
    return dict(strict=end,first_strict=first,followed=followed,
                strict20=all(strict[first:first+20]) if followed else None,
                lost=None if first is None else not end,
                tolerant=free and light and all(simultaneous[-10:]),
                other_run3=re.search('[123]{3}',hands[other]) is not None,
                supported=all(places[k][-10:]=='3'*10 for k in wanted),
                reversed_predicate=any(re.search('[13]',places[k][-10:]) for k in places if k not in wanted),
                local=dict(first=[t for t,_ in local],last=[v for _,v in local]))


def clock(obs,block,first):
    query = list(range(1,N+1,block))
    require(set(obs)=={'query_ticks','worker_ms_p50_p95','clock'} and pin(obs['query_ticks'])==pin(query)
            and set(obs['clock'])=={'full','first_strict'},'query schedule')
    q = obs['worker_ms_p50_p95']
    require(type(q) is list and len(q)==2 and all(type(v) is float and isfinite(v) for v in q)
            and 0<q[0]<=q[1],'invalid worker quantiles')
    full = obs['clock']['full']
    keys = set(('ticks sim_s wall_s wall_minus_sim_s sim_per_wall blocked_s request_union_s request_sum_s '
                'complete_calls inflight_calls nonblocking_inflight_s p50_ms p95_ms').split())
    for report,t in ((full,N),(obs['clock']['first_strict'],first)):
        if t is None:
            require(report is None,'clock for unobserved event')
            continue
        require(type(report) is dict and set(report)==keys and all(type(v) in (int,float) and isfinite(v)
                for v in report.values()) and all(type(report[k]) is int for k in
                ('ticks','complete_calls','inflight_calls')),'invalid clock structure')
        sim,wall,wait = [report[k] for k in ('sim_s','wall_s','blocked_s')]
        require(report['ticks']==t and abs(sim-t/20)<1e-7 and 0<wait<wall and
                wait==report['request_union_s']==report['request_sum_s'] and
                report['complete_calls']==sum(j<=t for j in query) and
                report['inflight_calls']==report['nonblocking_inflight_s']==0 and
                0<report['p50_ms']<=report['p95_ms'] and
                isclose(report['wall_minus_sim_s'],wall-sim,abs_tol=1e-9) and
                isclose(report['sim_per_wall'],sim/wall) and wait<=full['blocked_s'] and
                (wall<full['wall_s'] if t!=N else pin(report)==pin(full)),'inconsistent clock')


def check(doc,policy,i,row):
    ref = doc['rows'][i]
    expected = dict(index=i,key=ref['keys'][policy],policy=policy,profile=doc['profiles'][policy]['profile'],
                    roster=PLAN,proof=pin(ref),request=ref['request'])
    require(set(row)==set('ticket hardware exclusive_at_end physical online replay inputs chunks'.split())
            and pin(row['ticket'])==pin(expected) and row['hardware']==DEVICE and row['exclusive_at_end'] is True,
            'changed trial or failed device gate')
    x = row['physical']
    require(set(x)=={'commands','end','states','streams','close_segments'} and
            all(digest(x[k]) for k in ('commands','end','states')) and row['replay']==pin(x),'physical replay')
    closings = x['close_segments']
    require(type(closings) is list and all(type(t) is int and 3<=t<=N for t in closings) and
            all(t-s>=6 for s,t in zip(closings,closings[1:])),'bad close confirmations')
    block = BLOCKS[policy]
    lengths = [block]*(N//block)+([N%block] if N%block else [])
    c = row['chunks']
    require(set(c)=={'native','submitted','used'} and digest(c['native']) and pin(c['used'])==pin(lengths)
            and c['submitted']==x['commands'] and (N%block or c['native']==x['commands']) and
            type(row['inputs']) is list and len(row['inputs'])==len(lengths) and all(map(digest,row['inputs'])),
            'command or observation mismatch')
    result = outcome(ref,x['streams'])
    clock(row['online'],block,result['first_strict'])
    return result


def paired(rows,shard):
    doc = roster()
    slots = indices(shard)
    require(type(rows) is dict and set(rows)==set(BLOCKS),'both policies required')
    inputs,events = {},{}
    for policy in BLOCKS:
        require(type(rows[policy]) is list and len(rows[policy])==len(slots),'incomplete shard')
        events[policy] = []
        for i,row in zip(slots,rows[policy],strict=True):
            events[policy].append(check(doc,policy,i,row))
            digest0 = row['inputs'][0]
            require(inputs.setdefault(str(i),digest0)==digest0,'unequal first packet')
    require(all(inputs[str(i)]!=inputs[str(i^1)] for i in slots),'same first packet for opposite instructions')
    return dict(slots=slots,ledger=pin(rows),inputs=pin(inputs),events=pin(events),
                calls={k:sum(len(r['inputs']) for r in rows[k]) for k in rows},score=None)


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--shard',type=int,choices=range(-1,16),default=-1)
    ap.add_argument('--pin',required=True,help='canonical SHA-256 of both complete arrays from a trusted source')
    args = ap.parse_args()
    data = (read(HERE/'native-pilot.json') if args.shard==-1 else
            {k:read(HERE/f'{k}-shard{args.shard}.json.gz') for k in BLOCKS})
    require(pin(data)==args.pin,'unverified ledger')
    print(json.dumps(paired(data,args.shard),sort_keys=True))
