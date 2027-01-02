"""A second reader for the retired cohort: distance contrasts, body identities and logical bounds.

Read only. Does not import the trainer, action runner, or primary scorer.
"""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from audit501 import (POOLS, ROOMS, SCORES, TIMES, HERE, BASE, PLAN, FIT, GRAM_SOURCE, enc, distance,
                      need, read, pin, unarchive, supervision, judge)

REPORT = '0cde49a119182d67e52cfac13d1178bd2f49a574f6c7c201599e6a13b0a97b04'
ARCHIVE = '3709a65521ec597951a72abe7fb4ffa1684ba393d20c1750f8ae97971cde3b58'


def measured(i,pos,j,u,original):
    expected = original[i]['units'][pos*2]['motion']
    m = u['motion']
    need(m['key']==j['key'] and pin(dict(m,key=expected['key']))==pin(expected) and pin(m)==u['replayed'])
    need(enc(u['grants'])==enc([dict(start=0,end=280,limit=280,remaining=0,reason='completed',returned=True,can_act=False)])
         and u['acks']==pin([dict(start=t-1,end=t,remaining=280-t,writer='skill') for t in range(1,281)]))
    k = 2*j['slot']
    result = judge(m['signals'],k)
    return dict(actions=m['commands'],sim_us=m['sim_us'],replay_ns=u['replay_ns'],**u['elapsed'],
                gripped=bool(result['grips']),strict=result['strict'],tolerant=result['tolerant'],nominal=result['nominal20'],
                other_strict=judge(m['signals'],2-k)['strict'],regrasp=result['regrasp'],lost=result['lost_after_done'])


def intervals(rows):
    by = {}
    for x in rows:
        by.setdefault(x['index'],[]).append(x)
    need(len(by)==16 and all(len(z)==2 for z in by.values()))
    out = dict(planned=len(rows),starts=len(by),decisions=sum(x['side'] is not None for x in rows),
               replayed=sum(x['status']=='replayed' for x in rows))
    for key in ('match','strict','tolerant','nominal','other_strict','gripped'):
        low,high = [sum(x[key] if x[key] is not None else fill for x in rows) for fill in (0,1)]
        both = [sum(all(x[key] if x[key] is not None else fill for x in pair) for pair in by.values()) for fill in (0,1)]
        out[key] = dict(observed=low,bounds=[low,high],both_bounds=both)
    return out


def counts(rows,field):
    by,ct = {},Counter()
    for x in rows:
        by.setdefault((x['index'],x['target']),{})[x['arm']] = x
    need(len(by)==32 and all(set(z)=={'B','U'} for z in by.values()))
    empty = set()
    possible = [0,0]
    for (i,_),pair in by.items():
        b,u = [pair[k][field] for k in 'BU']
        if None in (b,u):
            empty.add(i)
        else:
            ct[('neither','anonymous_only','named_only','both')[int(b)*2+int(u)]] += 1
        for t in (0,1):
            possible[t] += (b if b is not None else t)-(u if u is not None else 1-t)
    ids = sorted(set(range(16))-empty)
    full = dict(indices=ids,starts=len(ids),requests=2*len(ids))
    for arm in 'BU':
        pairs = [[r[arm] for (idx,_),r in by.items() if idx==i] for i in ids]
        full[arm] = dict(correct=sum(x[field] for pair in pairs for x in pair),
                         both=sum(all(x[field] for x in pair) for pair in pairs),
                         switched=sum(len({x['selected'] for x in pair})==2 for pair in pairs))
    return dict(n=sum(ct.values()),net_bounds=possible,**{k:ct[k] for k in ('neither','anonymous_only','named_only','both')}),full


def audit(report):
    d,fit,mixed,v = [read(k+'.json') for k in ('plan','fit','views.plan','views')]
    need(pin(d)==PLAN and pin(fit)==FIT and pin(v)==GRAM_SOURCE and
         pin(mixed)=='54702078eca710751848c96dd47de828607dca08dc8fd331c9ecf396b1b2bc19')
    doc = unarchive(HERE,'observed')
    need(pin(doc)==report['evidence']==ARCHIVE and doc['plan']==PLAN and doc['complete_score'] is None)
    groups = supervision(mixed,v)
    previous = {g['index']:g for st in ('pilot','rest') for g in unarchive(BASE,st)['groups']}
    frames = {p['screen']['rgb']['agentview'] for p in v['views']}
    need(len(frames)==32 and len(previous)==16)
    output = []
    for n,(j,z) in enumerate(zip(d['jobs'],doc['positions'],strict=True),1):
        expected = ('interrupted' if n in (6,37) else 'replayed' if n<=33 else
                    'unverified_tape' if n<=36 else 'not_issued')
        i,a,k = j['index'],j['model'],j['slot']
        items = POOLS[(i//2)%2]
        name = items[k]
        base = dict(index=i,target=name.replace('_',' '),request=j['request'],arm=a[1],train=a[0],room=ROOMS[i//4],
                    status=expected)
        known,spared,fallback = groups[a]
        need(name not in known and (name in spared)==(a[1]=='B') and j['front'] not in frames and
             j['key']==z['key'] and z['status']==expected)
        u = z['record']
        pick = dict.fromkeys(['side','match','margin','selected'])
        motion = dict.fromkeys([*SCORES,*TIMES,'actions'])
        if n>37:
            need(u is None and z['receipt'] is None)
        else:
            margin = distance(fit['gram'],u['cross'],spared.get(name,fallback))
            side = 1 if margin>0 else -1
            pos = next(q for q in (0,1) if (1 if (q+i)%2 else -1)==side)
            need(enc(u['answer'])==enc(dict(side=side,margin=margin)) and pin(previous[i]['screens'][0])==u['screen'])
            pick = dict(margin=margin,side=side,selected=items[pos],match=pos==k)
            if expected=='replayed':
                motion = measured(i,pos,j,u,previous)
            else:
                need(set(u)=={'packet','answer','screen','cross'})
        output.append(dict(base,**pick,**motion))
    need(enc(output)==enc(report['rows']))
    live = [r for r in output if r['status']=='replayed']
    time = dict(replayed=len(live),ticks=sum(x['sim_us']//50000 for x in live),
                different_tapes=len({x['actions'] for x in live}),**{k:sum(r[k] for r in live) for k in TIMES})
    card = dict(planned=len(output),complete_score=None,status=dict(Counter(x['status'] for x in output)),
                observed_transport=time,arms={a:intervals([x for x in output if x['arm']==a]) for a in 'BU'},
                matched={},complete_starts_descriptive={})
    for field in ('strict','match'):
        card['matched'][field],card['complete_starts_descriptive'][field]=counts(output,field)
    need(enc(card)==enc(report['card']) and pin(report)==REPORT)
    return REPORT


if __name__=='__main__':
    print('verified distances, physical branches and known/unknown intervals:',audit(read('report.json')))
