"""Standard-library recount directly from the published per-tick columns, without the official scorer."""
from collections import Counter
from hashlib import sha256
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def check(ok):
    if not ok:
        raise ValueError('independent count failed')


def load(name):
    raw = (ROOT/name).read_bytes()
    return json.loads(gzip.decompress(raw) if name.endswith('.gz') else raw)


def digest(x):
    return sha256(json.dumps(x,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def audit():
    roster = load('plan.json')
    docs = load('pilot.json')+load('rest.json.gz')
    summary = load('card.json')
    check(digest(docs)==summary['receipts'] and digest(roster)==summary['plan'] and len(docs)==82)
    passed = []
    distinct = set()
    counts = Counter()
    for i,(job,d) in enumerate(zip(roster['jobs'],docs,strict=True)):
        surface,container,a,b = job['scene'].split('--')
        raw = d['physical']
        check(d['ticket']==dict(index=i,key=job['key'],roster=summary['plan']) and digest(raw)==d['replay'])
        check(job['semantic']==digest(sorted([['in',name+'_1',container+'_1_contain_region'] for name in (a,b)])))
        codes = raw['streams']['atoms']
        hands = raw['streams']['fingers']
        check(all(len(v)==560 and set(v)<=set('0123') for v in (*codes.values(),*hands.values())))
        def both(j):
            return int(codes['ar'][j])%2==int(codes['br'][j])%2==1
        def held(j):
            return codes['ar'][j]=='3' and hands[a+'_1'][j]=='0'
        if all(held(j) for j in range(270,280)):
            counts['eligible']+=1
            counts['retained']+=int(all(held(j) for j in range(550,560)))
            lost = [j for j in range(280,560) if not held(j)]
            counts['any_gap']+=int(bool(lost))
            counts['gap_ticks']+=len(lost)
            counts['gap_only_direct']+=int(bool(lost) and all(codes['ar'][j]=='1' and hands[a+'_1'][j]=='0' for j in lost))
        win = range(550,560)
        strict = all(both(j) and all(track[j]=='0' for track in hands.values()) for j in win)
        counts['strict']+=int(strict)
        collateral = raw['streams']['collateral']
        minimal = collateral['contact_ticks']<=2 and all(v['max_mm']<=10+1e-9 and v['max_deg']<=10+1e-9
                                                       for v in collateral['by_body'].values())
        counts['tolerant']+=int(minimal and all(both(j) and hands[a+'_1'][j]==hands[b+'_1'][j]=='0' for j in win))
        correct = all(codes['ar'][j]==codes['br'][j]=='3' and codes['ap'][j] in '02' and codes['bp'][j] in '02' for j in win)
        transport = all(all(v is not None for v in stage) for stage in raw['events'])
        if strict and correct and transport:
            passed.append(i)
            distinct.add((container,a,b))
    official = summary['summary']['all']
    check(passed==summary['summary']['accepted'] and len(distinct)==official['witnessed_semantics'])
    check(all(counts[k]==official[k] for k in ('strict','tolerant')))
    check(all(counts[k]==official['first'][k] for k in ('eligible','retained','any_gap','gap_ticks')))
    check(counts['gap_only_direct']==official['first']['exploratory']['only_direct_contact'])
    return dict(counts,controls=len(docs),witnessed=len(passed),witnessed_semantics=len(distinct))


if __name__=='__main__':
    print(json.dumps(audit(),sort_keys=True))
