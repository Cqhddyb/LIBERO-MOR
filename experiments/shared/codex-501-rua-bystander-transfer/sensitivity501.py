"""Complete decision ledger and missing-outcome bounds. Never synthesize a motion for a decision."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import read501 as bank
from read501 import HERE, canonical, digest, fit, need, read, save, sha, task

PLAN = '4186166db10eb5eee48ce7100f95dbadbb001762b8632aa21325704052364f0c'
PERMIT = '2764f03201d3f6b9df57b86229b0d68401f847e2dc4816a9d36d8661e833038e'
FRONTIER = 'a57b8d11f81b0197db28ff41a24f0e70d51e85b6a2c2cfaf5cb5b65f3bf70916'
SCORES = ('gripped','strict','tolerant','nominal','other_strict','regrasp','lost')
DURATION = ('replay_ns','sim_us',*bank.FIELDS)
MISSING = ('actions',*SCORES,*DURATION)


def cut(data,j,u):
    need(set(u)=={'answer','screen','packet','cross'} and u['screen']==j['screen'], 'no motion on cut slot')
    d,training,_ = data
    q = task.generate(j['index'],2*j['slot'])[0]
    name = fit.learner.requested(q['instruction'])
    fit.gram_row(u['cross'])
    ans = fit.score(d['actors'][j['model']]['labels'],training['gram'],u['cross'],name)
    need(canonical(ans)==canonical(u['answer']) and
         digest([j['weights'],sha(q['instruction'].encode()),j['front']])==u['packet'],'cut decision mismatch')
    selected = int(ans['side']!=j['first_sign'])
    return dict(index=j['index'],request=j['request'],target=name,room=q['room'],arm=j['model'][1],train=j['model'][0],
                selected=q['items'][selected],side=ans['side'],margin=ans['margin'],match=selected==j['slot'],
                **dict.fromkeys(MISSING))


def derive(p,data,doc,front):
    need(digest(p)==PLAN and digest(front)==FRONTIER and doc['complete_score'] is None and
         set(doc)=={'permit','grid','complete_score','units'} and doc['permit']==PERMIT and doc['grid']==PLAN,
         'unexpected audit scope')
    rows,cross = [],{}
    for pos,(j,u,stamp) in enumerate(zip(p['jobs'],doc['units'],front['slots'],strict=True)):
        need(bank.keyset(j)==stamp['ids'] and cross.setdefault(j['index'],u['cross'])==u['cross'], 'identity drift')
        if stamp['state']=='unknown':
            need(pos==5 and stamp['primary']==digest(u),'unknown moved')
            x = cut(data,j,u)
        else:
            if pos<5:
                original = {k:z for k,z in u.items() if k not in ('replayed','replay_ns')}
                need(stamp['state']=='replay' and stamp['primary']==digest(original),'old primary mismatch')
            else:
                need(pos>5 and stamp['state']=='unused' and stamp['primary'] is None,'reissued position')
            x = bank.item(data,j,u)
        rows.append(x)
    return rows


def bounds(bits):
    need(all(z is None or type(z) is bool for z in bits),'not binary')
    return [bits.count(True),len(bits)-bits.count(False)]


def joined(a,b):
    if a is False or b is False:
        return False
    return True if a is True and b is True else None


def per_arm(rows):
    by_start = defaultdict(list)
    for r in rows:
        need(type(r['match']) is bool and r['side'] in (-1,1) and
             all((r[k] is None)==(r['strict'] is None) for k in MISSING), 'incomplete matched row')
        by_start[r['index']].append(r)
    pairs = list(by_start.values())
    need(all(len(z)==2 and len({x['request'] for x in z})==2 for z in pairs),'missing instruction')
    ok = [r for r in rows if r['strict'] is not None]
    return dict(requests=len(rows),starts=len(pairs),routed=sum(x['match'] for x in rows),
                switched=sum(a['side']!=b['side'] for a,b in pairs),ties=sum(x['margin']==0 for x in rows),
                both_routed=sum(a['match'] and b['match'] for a,b in pairs),
                physical_observed=len(ok),physical_missing=len(rows)-len(ok),
                confirmed={k:sum(x[k] for x in ok) for k in SCORES},
                limits={k:bounds([x[k] for x in rows]) for k in SCORES},
                both_strict=bounds([joined(a['strict'],b['strict']) for a,b in pairs]),
                timings_observed={k:sum(x[k] for x in ok) for k in DURATION})


def comparison(rows):
    a,b = [{x['request']:x for x in rows if x['arm']==label} for label in 'BU']
    need(a.keys()==b.keys() and len(a)*2==len(rows) and a and all(a[k]['index']==b[k]['index'] for k in b),
         'unmatched arms')
    def counts(field,fill):
        def outcome(x):
            return x[field] if x[field] is not None else fill
        pairs = Counter((outcome(a[k]),outcome(b[k])) for k in a)
        return dict(both=pairs[True,True],named_only=pairs[True,False],anonymous_only=pairs[False,True],
                    neither=pairs[False,False],net=pairs[True,False]-pairs[False,True])
    need(sum(x['strict'] is None for x in rows)<=1,'only one allowed physical gap')
    lo,hi = [counts('strict',fill) for fill in (False,True)]
    return dict(route=counts('match',None),strict={k:sorted([lo[k],hi[k]]) for k in lo})


def summarize(rows):
    need(len(rows)==64 and [k for k,r in enumerate(rows) if r['strict'] is None]==[5], 'wrong scope')
    live = [r for r in rows if r['strict'] is not None]
    kept = [r for r in live if r['index']!=rows[5]['index']]
    grouped = {}
    for arm in 'BU':
        subset = [r for r in rows if r['arm']==arm]
        grouped[arm] = dict(all=per_arm(subset),**{k:{val:per_arm([r for r in subset if r[k]==val])
                       for val in sorted({r[k] for r in subset})} for k in ('room','train')})
    return dict(complete_score=None,decisions=len(rows),physical=len(live),different_tapes=len({r['actions'] for r in live}),
                arms=grouped,comparison=comparison(rows),complete_starts_descriptive=bank.card(kept))


def collect():
    p,data = bank.locked()
    doc = bank.unpack(HERE/'partial.json.gz')
    need(digest(read(HERE/'partial.release.json'))==PERMIT and
         read(HERE/'partial.seal.json')==dict(evidence=digest(doc),grid=PLAN,permit=PERMIT),'wrong release or seal')
    rows = derive(p,data,doc,read(HERE/'interruption.json'))
    return dict(evidence=digest(doc),card=summarize(rows),rows=rows)


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--save',type=Path)
    cli.add_argument('--expect')
    args = cli.parse_args()
    report = collect()
    if args.expect:
        need(digest(report)==args.expect,'changed report')
    if args.save:
        save(args.save,report)
    print('report',digest(report))
    for k,z in report['card']['arms'].items():
        print(k,canonical(z['all']))
    print('paired',canonical(report['card']['comparison']))
