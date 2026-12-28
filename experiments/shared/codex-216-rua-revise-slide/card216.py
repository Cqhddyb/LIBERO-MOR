"""Recount the mid-push command revision, exact prefix controls and paired endpoints."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'codex-213-atlas-slide-handoff'))
from card213 import digest, encode, need, read, save, screen, sha, slide
import vla_diag_rua_revision as lineage
import vla_diag_rua_revise_slide as task

PILOT = 'c7c8f616bfb2122dccd97fc2e45764aeaa0aa598ef3fe98494656f550a71b51c'
PILOT_CARD = '722d4bac6b95b9b54c248328e28a007b8e481267cf1e231bd76c911c107d644d'
BRANCHES = ('keep','flush','drain')
ARMS = ((-1,'idle'),) + tuple((g,b) for g in range(4) for b in BRANCHES)
CUTS = (task.CUT, task.CUT + task.DRAIN, slide.TICKS)
RULE = 'atlas-interrupt-dsd-130-150-v1'


def job(index,arm,branch):
    need(type(arm) is int and (arm,branch) in ARMS,'bad assignment')
    meta,text = task.generate(index,max(arm,0))
    updates = [[0,meta['instruction']]]
    if branch in ('flush','drain'):
        updates.append([task.CUT,task.STOP])
    key = sha(encode([RULE,meta['request'],branch,updates]))
    return dict(meta,key=key,arm=arm,branch=branch,updates=updates),text


def schedule():
    groups = [[job(i,*a)[0] for a in ARMS] for i in range(len(task.STARTS))]
    rows = [j for group in groups for j in group]
    need(len({j['key'] for j in rows}) == 104 and len({j['request'] for j in rows}) == 32 and
         len({tuple(j['semantic']) for j in rows}) == 6 and len({j['graph'] for j in rows}) == 8 and
         len({j['seed'] for j in rows}) == 8, 'duplicate starts or requests')
    return dict(rule=RULE,task=task.VERSION,geometry=task.geometry.VERSION,lineage=lineage.VERSION,
                hz=20,horizon=slide.TICKS,wall_ns=slide.WALL_NS,reset=30,pilot=0,
                grant=[131,150],change_after=task.CUT,drain=task.DRAIN,groups=groups)


def locked():
    plan = schedule()
    need(encode(read(HERE/'plan.json')) == encode(plan),'plan drift')
    return sha(encode(plan))


def check(j,r,start):
    need(set(r)=={'key','motion','direct_ns','hybrid_ns','grant','spent_rejected','replayed'} and
         r['key']==j['key'] and r['spent_rejected'] is True,'unknown or incomplete return')
    grant = dict(start=130,limit=150,end=150,remaining=130,reason='completed',returned=True,physical_can_act=True)
    need(encode(r['grant'])==encode(grant) and all(type(r[k]) is int and 0<r[k]<slide.WALL_NS
         for k in ('direct_ns','hybrid_ns')),'grant or budget mismatch')
    m = r['motion']
    need(set(m)=={'reset','sim_us','prefixes','signals','contacts','origins'} and m['reset']==start['reset']
         and type(m['sim_us']) is int and m['sim_us']==14000000 and sha(encode(m))==r['replayed'],
         'incomplete or different replay')
    need(type(m['prefixes']) is list and len(m['prefixes'])==len(CUTS),'missing prefixes')
    for n,proof in zip(CUTS,m['prefixes'],strict=True):
        need(type(proof) is list and len(proof)==3 and type(proof[0]) is int and proof[0]==n and
             digest(proof[1]) and digest(proof[2]), 'bad action/state binding')
    use = lineage.recount(j['key'],j['updates'],m['origins'],slide.TICKS)
    expected = [[151,170]] if j['branch']=='drain' else []
    need(use['stale_intervals']==expected, 'unregistered queue behavior')
    if j['branch']=='idle':
        for goal in range(4):
            x = slide.score(m['signals'],goal)
            need(x['first_contact'] is None and x['first_zone'] is None and not x['nominal20'] and
                 not x['terminal'] and not x['pushed'], 'idle false positive')
        idle = task.score(m['signals'],m['contacts'],0)
        need(not idle['opportunity'] and idle['stop_strict'] is None,'static opportunity')
        return None
    return dict(origin=use,**task.score(m['signals'],m['contacts'],j['arm']))


def compare(arms,results):
    """Compare matched histories even when the target was not moving at revision."""
    keep,flush,drain = (r['motion'] for r in arms)
    for i,other in enumerate((flush,drain)):
        n = CUTS[i]
        need(keep['prefixes'][:i+1]==other['prefixes'][:i+1] and all(
            keep[k][:n]==other[k][:n] for k in ('signals','contacts')), 'unmatched prefix')
    for i,other in enumerate((flush,drain)):
        need(keep['prefixes'][i+1][1] != other['prefixes'][i+1][1], 'no command intervention')
    need(len({s['opportunity'] for s in results})==1,'outcome-dependent opportunity')


def group(i,doc,plan):
    need(set(doc)=={'index','plan','screen','arms'} and type(doc['index']) is int and doc['index']==i
         and doc['plan']==plan and type(doc['arms']) is list, 'changed start')
    eligible = screen(doc['screen'])
    need(len(doc['arms'])==(len(ARMS) if eligible else 0),'incomplete group')
    if not eligible:
        return []
    scores = [check(job(i,*a)[0],r,doc['screen']) for a,r in zip(ARMS,doc['arms'],strict=True)]
    rows = []
    for g in range(4):
        first = 1+3*g
        j,_ = job(i,g,'keep')
        results = scores[first:first+3]
        compare(doc['arms'][first:first+3],results)
        rows.append(dict(start=i,request=j['request'],room=j['room'],goal=g,target=j['semantic'][0],
                         direction=j['semantic'][1],opportunity=results[0]['opportunity'],
                         **dict(zip(BRANCHES,results,strict=True))))
    return rows


def counts(rows):
    offered = [r for r in rows if r['opportunity']]
    by_branch = {}
    for b in BRANCHES:
        values = [r[b] for r in rows]
        by_branch[b] = dict(
            n=len(values), stale_ticks=sum(s['origin']['stale_ticks'] for s in values),
            **{k:sum(bool(s[k]) for s in values) for k in ('contact_at_cut','keep_terminal','keep_strict',
                'keep_tolerant','bystander_ticks','support_gap3','safe')},
            first3={k:sum(s['geometry']['first3'][k] is not None for s in values)
                    for k in ('bilateral','same_side','opposed','facing','facing_lift')},
            **{k:sum(r[b][k] for r in offered) for k in ('stop_strict','stop_tolerant')})
    paired = dict.fromkeys(('neither','drain_only','flush_only','both'),0)
    for r in offered:
        paired[tuple(paired)[2*int(r['flush']['stop_strict'])+int(r['drain']['stop_strict'])]] += 1
    return dict(requests=len(rows),starts=len({r['start'] for r in rows}),opportunities=len(offered),
                opportunity_starts=len({r['start'] for r in offered}),by_branch=by_branch,strict_stop=paired,
                peak_um=[[r['start'],r['goal'],r['flush']['peak_after_um'],r['drain']['peak_after_um'],
                          r['drain']['peak_after_um']-r['flush']['peak_after_um']] for r in offered])


def report(docs,pilot):
    plan = locked()
    need(type(docs) is list and len(docs)==(1 if pilot else len(task.STARTS)),'unfinished roster')
    rows = [r for i,d in enumerate(docs) for r in group(i,d,plan)]
    passed = any(all(r['keep']['keep_strict'] for r in pair) and any(r['opportunity'] for r in pair)
                 for pair in ([r for r in rows if r['start']==0 and r['goal']//2==j] for j in (0,1))
                 if len(pair)==2)
    need(pilot or passed,'pilot gate missing')
    def split(field):
        return {v:counts([r for r in rows if r[field]==v]) for v in sorted({r[field] for r in rows})}
    return dict(plan=plan,pilot_only=pilot,pilot_passed=passed,groups=len(docs),policy_calls=0,
                exclusions=[d['index'] for d in docs if not d['arms']],receipts=sha(encode(docs)),
                grants=sum(len(d['arms']) for d in docs),counts=counts(rows),
                by_room=split('room'),by_target=split('target'),rows=rows)


REST = 'f15d8f563cc78593b01499ce022ab0a3429c0e9ed86bbd4d29a45642bb95bf75'
FULL = '1fd68410ecdd5fd06e6be13877c8df06f7ac3f5ff46f3d9ea4730a98f3d81f18'


def first_violation(rows,goal):
    """Supplementary timing only. Do not select new opportunities from this field."""
    slide.validate(rows)
    j = goal//2
    k = j*4
    for t,r in enumerate(rows,1):
        if (abs(r[k+2])>5000 or r[k+3]>10000 or r[12] & (7 ^ (1<<j)) or
            any(sum(v*v for v in r[start:start+3])>10000**2 or r[start+3]>10000
                for start in (0,4,8) if start!=k)):
            return t
    return None


def verified(pilot=False):
    docs = [read(HERE/'pilot.json.gz',PILOT)]
    if not pilot:
        docs.extend(read(HERE/'rest.json.gz',REST))
    card = report(docs,pilot)
    need(sha(encode(card))==(PILOT_CARD if pilot else FULL),'changed results')
    supplement = {}
    for r in card['rows']:
        g = r['goal']
        arms = docs[r['start']]['arms'][1+3*g:4+3*g]
        first = {b:first_violation(a['motion']['signals'],g) for b,a in zip(BRANCHES,arms,strict=True)}
        need(len({t if t and t<=task.CUT else None for t in first.values()})==1,'changed pre-return history')
        supplement[r['request']] = first
    return card,supplement


def overview(card,supplement):
    from statistics import median
    counts = card['counts']
    offsets = counts['peak_um']
    prior = [r for r in card['rows'] if (supplement[r['request']]['keep'] or slide.TICKS)<=task.CUT]
    return dict(earlier_violation=len(prior),opportunities_with_earlier_violation=sum(r['opportunity'] for r in prior),
                increases=sum(row[4]>0 for row in offsets),
                median_peak_um={k:median(row[i] for row in offsets) if offsets else None
                                for i,k in enumerate(('flush','drain','paired_difference'),2)})


def display():
    card,supplement = verified()
    c = card['counts']
    print('216 | physical controls only | matched grants',card['grants'],'| requests / starts',
          c['requests'],c['starts'],'| keep strict',c['by_branch']['keep']['keep_strict'])
    print('216 | stop opportunities',c['opportunities'],'| strict by queue',c['strict_stop'],
          '| injected 20-tick tail, not a natural fault rate |',overview(card,supplement))


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument('--freeze',action='store_true')
    mode.add_argument('--pilot',action='store_true')
    args = ap.parse_args()
    if args.freeze:
        save(HERE/'plan.json',schedule())
        print(locked())
    else:
        card,supplement = verified(args.pilot)
        print(overview(card,supplement))
        print(sha(encode(card)),card['pilot_passed'],card['grants'],card['exclusions'])
        print(card['counts'])
