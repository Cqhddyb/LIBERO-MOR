"""Independent signed-distance readout, physical recount by real body and grant verification.

No trainer, issuer, actuator or simulator imports. The viewer supplies the digest of the
report to compare against. Does not prove that private images came from a simulator.
"""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent/'codex-438-atlas-lift-return'
sys.path.insert(0,str(BASE))
from audit438 import judge

PLAN = '4186166db10eb5eee48ce7100f95dbadbb001762b8632aa21325704052364f0c'
FIT = '68b067b5fd091149afe5ac3c683aae1c34ad54aa4e9a81c3fb449c5b02e47960'
GRAM_SOURCE = '38a7ffcf14d3a39391b0d408827798b220848c56ec77bcc447e04cafd70d3992'
POOLS = (('butter','chocolate_pudding'),('cream_cheese','macaroni_and_cheese'))
ROOMS = ('main','kitchen','living','study')


def need(value):
    if not value:
        raise ValueError('independent verification failed')


def enc(x):
    return json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode('ascii')


def pin(x):
    return sha256(enc(x)).hexdigest()


def read(name):
    return json.loads((HERE/name).read_bytes())


def unarchive(base,stage):
    raw = gzip.decompress((base/(stage+'.json.gz')).read_bytes())
    doc = json.loads(raw)
    need(raw==enc(doc)+b'\n' and pin(doc)==json.loads((base/(stage+'.seal.json')).read_bytes())['evidence'])
    return doc


def distance(mat,cross,g):
    # Signed contrast of squared distances to all reference frames in this group.
    # A term ||test||² need not be known: its coefficient is zero.
    need(g and sum(g.values())==0 and len(cross)==len(mat) and all(type(x) is int for x in cross))
    delta = 0
    for i,s in g.items():
        pair_sum = sum(mat[i][i]+mat[k][k]-2*mat[i][k] for k in g)
        delta += s*(pair_sum-len(g)*(mat[i][i]-2*cross[i]))
    need(delta%2==0)
    return delta//2


def supervision(mixed,views):
    plans = read('fit.plan.json')
    need(pin(plans)=='83e44cebc7d2c3519eb59363dfb1299e1b4db625d90e36a1b31906f9cb858a88')
    inputs = {}
    for name,obj in plans['actors'].items():
        fold = 'XY'.index(name[0])
        known,spared = {},{}
        for i,(row,pic) in enumerate(zip(mixed['rows'],views['views'],strict=True)):
            two = row['pair']
            need(all(n in pool for n,pool in zip(two,POOLS,strict=True)) and min(pic['screen']['pixels'][:2])>=12)
            chosen = pic['sign']*(1-2*fold)
            take,other = two[fold],two[1-fold]
            expected = [take.replace('_',' '),other.replace('_',' ') if name[1]=='B' else None,chosen]
            need(row['key']==pic['key'] and enc(obj['labels'][i])==enc(expected))
            known.setdefault(take,{})[i] = chosen
            if name[1]=='B':
                spared.setdefault(other,{})[i] = -chosen
        fallback = {i:side for table in known.values() for i,side in table.items()}
        need(len(fallback)==32 and all(len(z)==16 and sum(z.values())==0 for z in (*known.values(),*spared.values())))
        inputs[name] = known,spared,fallback
    return inputs


SCORES = ('gripped','strict','tolerant','nominal','other_strict','regrasp','lost')
TIMES = ('replay_ns','sim_us','setup_ns','wait_ns','camera_ns','control_ns','wall_ns')


def limits(items,field):
    bits = [r[field] for r in items]
    return [sum(fill if x is None else x for x in bits) for fill in (0,1)]


def recount(items):
    per_start = {}
    for row in items:
        per_start.setdefault(row['index'],[]).append(row)
    pairs = list(per_start.values())
    need(all(len(z)==2 and len({x['target'] for x in z})==2 for z in pairs))
    live = [x for x in items if x['strict'] is not None]
    return dict(requests=len(items),starts=len(pairs),routed=sum(x['match'] for x in items),
                switched=sum(a['selected']!=b['selected'] for a,b in pairs),ties=sum(not x['margin'] for x in items),
                both_routed=sum(all(x['match'] for x in z) for z in pairs),physical_observed=len(live),
                physical_missing=len(items)-len(live),confirmed={k:sum(r[k] for r in live) for k in SCORES},
                limits={k:limits(items,k) for k in SCORES},
                both_strict=[sum(all(x['strict'] is True or (x['strict'] is None and fill) for x in z) for z in pairs)
                             for fill in (False,True)],
                timings_observed={k:sum(r[k] for r in live) for k in TIMES})


def complete(items):
    d = recount(items)
    need(d['physical_missing']==0)
    return dict(n=len(items),starts=d['starts'],both_strict=d['both_strict'][0],changed_side=d['switched'],
                ties=d['ties'],match=d['routed'],**d['confirmed'],**d['timings_observed'])


def compare(items,field,fill):
    d = {}
    for r in items:
        d.setdefault((r['index'],r['target']),{})[r['arm']] = r[field] if r[field] is not None else fill
    need(2*len(d)==len(items))
    counts = Counter(('neither','anonymous_only','named_only','both')[int(x['U'])+2*int(x['B'])] for x in d.values())
    return {k:counts[k] for k in ('both','anonymous_only','named_only','neither')}


def grouped(items,fn):
    return dict(all=fn(items),**{k:{val:fn([x for x in items if x[k]==val]) for val in {x[k] for x in items}}
                                 for k in ('room','train')})


def summarize(outputs):
    gap, = [x for x in outputs if x['strict'] is None]
    full = [r for r in outputs if r['index']!=gap['index']]
    need(len(full)==60 and len(outputs)==64)
    by_arm = {name:grouped([x for x in outputs if x['arm']==name],recount) for name in 'BU'}
    same = {name:grouped([x for x in full if x['arm']==name],complete) for name in 'BU'}
    sub = dict(requests=30,executions=60,starts=15,different_tapes=len({x['actions'] for x in full}),
               target_trained_live=None,paired=compare(full,'strict',None),**same)
    lo,hi,match = compare(outputs,'strict',0),compare(outputs,'strict',1),compare(outputs,'match',None)
    for d in (lo,hi,match):
        d['net'] = d['named_only']-d['anonymous_only']
    return dict(complete_score=None,decisions=64,physical=63,different_tapes=len({x['actions'] for x in outputs}-{None}),
                arms=by_arm,comparison=dict(route=match,strict={k:sorted((lo[k],hi[k])) for k in lo}),
                complete_starts_descriptive=sub)


def audit(report):
    plan,fit,mixed,views = [read(k+'.json') for k in ('plan','fit','views.plan','views')]
    need(pin(plan)==PLAN and pin(fit)==FIT and pin(views)==GRAM_SOURCE and
         pin(mixed)=='54702078eca710751848c96dd47de828607dca08dc8fd331c9ecf396b1b2bc19')
    groups = supervision(mixed,views)
    train_views = {v['screen']['rgb']['agentview'] for v in views['views']}
    reference = {g['index']:g for st in ('pilot','rest') for g in unarchive(BASE,st)['groups']}
    need(len(train_views)==32 and len(reference)==16)
    entered,outputs = set(),[]
    evidence = unarchive(HERE,'partial')
    frontier = read('interruption.json')
    need(pin(frontier)=='a57b8d11f81b0197db28ff41a24f0e70d51e85b6a2c2cfaf5cb5b65f3bf70916' and
         evidence['grid']==PLAN and evidence['complete_score'] is None and report['evidence']==pin(evidence) and
         pin(read('partial.release.json'))==evidence['permit']=='2764f03201d3f6b9df57b86229b0d68401f847e2dc4816a9d36d8661e833038e')
    draws = {}
    for idx,(j,u,t) in enumerate(zip(plan['jobs'],evidence['units'],frontier['slots'],strict=True)):
        i,a = j['index'],j['model']
        target = POOLS[(i//2)%2][j['slot']]
        known,spared,fallback = groups[a]
        need(target not in known and (target in spared)==(a[1]=='B') and j['front'] not in train_views and
             t['ids'][0]==j['key'] and j['key'] not in entered and draws.setdefault(i,u['cross'])==u['cross'])
        entered.add(j['key'])
        margin = distance(fit['gram'],u['cross'],spared.get(target,fallback))
        sign = 1 if margin>0 else -1
        need(enc(u['answer'])==enc(dict(side=sign,margin=margin)))
        by_body = reference[i]
        need(u['screen']==pin(by_body['screens'][0]))
        pos = next(k for k in (0,1) if (1 if (i+k)%2 else -1)==sign)
        k = j['slot']
        decision = dict(index=i,request=j['request'],target=target.replace('_',' '),room=ROOMS[i//4],arm=a[1],train=a[0],
                        selected=POOLS[(i//2)%2][pos],side=sign,margin=margin,match=k==pos)
        if idx==5:
            need(t['state']=='unknown' and pin(u)==t['primary'] and set(u)=={'cross','screen','answer','packet'})
            outputs.append(dict(decision,**dict.fromkeys(['actions',*SCORES,*TIMES])))
            continue
        if idx<5:
            need(t['state']=='replay' and pin({k1:v for k1,v in u.items() if k1 not in ('replayed','replay_ns')})==t['primary'])
        else:
            need(t['state']=='unused' and t['primary'] is None)
        chosen = by_body['units'][2*pos]['motion']
        m = u['motion']
        need(pin(m)==u['replayed'] and pin(dict(m,key=chosen['key']))==pin(chosen) and j['key']==m['key'])
        need(enc(u['grants'])==enc([{'start':0,'end':280,'limit':280,'reason':'completed',
                                     'remaining':0,'returned':True,'can_act':False}]) and
             pin([{'end':t1,'start':t1-1,'remaining':280-t1,'writer':'skill'} for t1 in range(1,281)])==u['acks'])
        ok,other = judge(m['signals'],2*k),judge(m['signals'],2-2*k)
        outputs.append(dict(decision,strict=ok['strict'],tolerant=ok['tolerant'],gripped=bool(ok['grips']),
                            nominal=ok['nominal20'],other_strict=other['strict'],lost=ok['lost_after_done'],
                            regrasp=ok['regrasp'],actions=chosen['commands'],sim_us=14_000_000,
                            replay_ns=u['replay_ns'],**u['elapsed']))
    need(enc(outputs)==enc(report['rows']) and len(entered)==64 and enc(summarize(outputs))==enc(report['card']))
    return pin(report)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('report',type=Path)
    cli.add_argument('--expect',required=True)
    args = cli.parse_args()
    result = json.loads(args.report.read_bytes())
    need(pin(result)==args.expect and audit(result)==args.expect)
    print('distance contrasts, body-specific grades, authority and bounds verified',args.expect)
