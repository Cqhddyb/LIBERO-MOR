"""Observation-only audit: consecutive touch, opposition, facing and height on matched targets."""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-214-rua-contact-geometry'))
from card214 import digest, encode, geometry, low, need, read, save, sha

SOURCES = {
    'MolmoAct2': ('codex-190-atlas-low-policy-panel', 'eb2b011990803dd4c76b2b313d7d9ffde1878c41571f2b4e602465e0eb94a2e5',
                  'b2ebb9ffede3c06da2f2a71de96adcb9617eec747163aa79146291e06baa5848'),
    'TBD-VLA': ('codex-191-atlas-low-second-policy', '005c22207fd1d16cc5b0b674a9d98733e0121c74b650f0eb0d70c84ec3e3dd24',
                'f7699d0c45f840bfbcb471fd38eae1023791307d1c959fca6667ebc5b3eff6ea')}
TRACKS = ('no_B','B_no_O','O_no_F','F_no_L','L')
CORE = ('bilateral','opposed','facing','facing_lift')
EXTRA = ('aligned','mixed','bilateral_lift','raised_without_facing_lift')
LABELS = ('strict','tolerant','lost_by_end','regrasp')
VERSION = 'low-target-contact-audit-v1'


def archived(model):
    name, pin, receipts = SOURCES[model]
    root = HERE.parent/name
    plan = read(root/'plan.json', pin)
    rows = read(root/'pilot.json')
    for k in range(6):
        rows.extend(read(root/f'shard{k}.json.gz'))
    rows.sort(key=lambda r:r['ticket']['slot'])
    need(len(rows)==len(plan['keys'])==240 and len(plan['starts'])==40 and
         plan['goals']==list(low.base.ASSIGNMENTS) and sha(encode(rows))==receipts, 'prior ledger drift')
    return plan,rows


@lru_cache(None)
def sources():
    both = {name:archived(name) for name in SOURCES}
    need(len({sha(encode(p['starts'])) for p,_ in both.values()})==1, 'unmatched starts')
    tasks = []
    for start in range(40):
        for g in range(4):
            i = 6*start+g
            for model,(plan,rows) in both.items():
                proof,goal,doc = plan['starts'][start],plan['goals'][g],rows[i]
                scene = low.SCENES[proof['scene']]
                meta,text = scene.compile(0,goal)
                name = scene.assignments(goal)[0][0]
                result = doc['result']
                phys = result['physical']
                ticket = dict(slot=i,key=plan['keys'][i],roster=sha(encode(plan)),profile=plan['profile'],
                              proof=sha(encode(proof)))
                need(doc['exclusive_at_end'] is True and encode(ticket)==encode(doc['ticket']) and
                     result['key']==ticket['key'] and result['goal']==goal and result['condition']=='clean' and
                     sha(encode(phys))==result['replay'] and phys['process']['terminal']['horizon']==280 and
                     meta['seed']==proof['seed'] and meta['start_id']==proof['start'], 'incorrect parent')
                item = dict(slot=len(tasks),policy=model,index=i,request=meta['request_id'],target=name,
                            start=start,room=scene.arena,key=ticket['key'],task=meta['bddl_sha256'],
                            receipt=sha(encode(doc)),commands=phys['commands_sha256'],states=phys['states_sha256'])
                item['observation'] = sha(encode([VERSION,geometry.VERSION,item]))
                tasks.append((item,proof,text,doc))
    need(len(tasks)==len({j['key'] for j,*_ in tasks})==320 and len({j['target'] for j,*_ in tasks})==6
         and not {j['target'] for j,*_ in tasks} & {'butter','chocolate_pudding'} and
         len({j['request'] for j,*_ in tasks})==160, 'assignment leak or collision')
    return tasks


def schedule():
    return dict(schema=VERSION,geometry=geometry.VERSION,horizon=280,hz=20,pilot=list(range(8)),
                jobs=[x[0] for x in sources()])


def locked():
    plan = schedule()
    need(encode(read(HERE/'plan.json'))==encode(plan), 'plan drift')
    return sha(encode(plan))


def starts(flags):
    """A new bilateral run requires three off samples since the previous confirmed run."""
    result = []
    active = False
    streak = 0
    for t,v in enumerate(flags,1):
        streak = 0 if v==active else streak+1
        if streak == 3:
            active = not active
            streak = 0
            if active:
                result.append(t)
    return result


def events(samples):
    need(type(samples) is list and len(samples)==280,'incomplete target history')
    modes = [geometry.classify(r,directed=False) for r in samples]
    touched = [bool(l or r) for z,l,r,*_ in samples]
    bilateral = [bool(l and r) for z,l,r,*_ in samples]
    bits = dict(bilateral=bilateral,opposed=[x[0]=='opposed' for x in modes],facing=[x[1] for x in modes],
                facing_lift=[x[1] and r[0]>=30000 for x,r in zip(modes,samples,strict=True)],
                aligned=[x[0]=='aligned' for x in modes],mixed=[x[0]=='mixed' for x in modes],
                bilateral_lift=[v and r[0]>=30000 for v,r in zip(bilateral,samples,strict=True)])
    t = {k:geometry.first3(v) for k,v in bits.items()}
    flags = {k:v is not None for k,v in t.items()}
    flags['raised_without_facing_lift'] = flags['bilateral_lift'] and not flags['facing_lift']
    depth = sum(flags[k] for k in CORE)
    need(all(flags[k] == (i<depth) for i,k in enumerate(CORE)), 'non-nested signals')
    return dict(touch=touched.index(True)+1 if any(touched) else None,grips=starts(bilateral),
                stage=TRACKS[depth],first3=t,**flags)


def check(k,d):
    job,_,_,ref = sources()[k]
    need(set(d)=={'slot','observation','states','commands','points','samples'} and
         type(d['slot']) is int and all(d[n]==job[n] for n in ('slot','observation','states','commands'))
         and digest(d['points']), 'observation drift')
    held = ref['result']['physical']['process']
    terminal = held['terminal']
    x = events(d['samples'])
    need(x['touch']==terminal['touch_first'] and x['first3']['bilateral']==terminal['grasp_first'] and
         held['stable_grips']=={job['target']+'_1':x['grips']} and held['regrasp']==(len(x['grips'])>1),
         'old contact times disagree')
    return dict(**{key:job[key] for key in ('slot','request','start','policy','target','room')},**x,
                strict=terminal['strict'],tolerant=held['quality']['tolerant'],
                lost_by_end=terminal['endpoint_strict_loss'] is True,regrasp=held['regrasp'])


def counts(rows):
    result = dict(n=len(rows))
    result.update({k:sum(r[k] for r in rows) for k in CORE+EXTRA+LABELS})
    result['stages'] = {}
    for name in TRACKS:
        group = [r for r in rows if r['stage']==name]
        result['stages'][name] = dict(n=len(group),**{k:sum(r[k] for r in group) for k in LABELS})
    need(sum(x['n'] for x in result['stages'].values())==len(rows),'missing category')
    return result


def paired(rows):
    pairs = list(zip(rows[::2],rows[1::2],strict=True))
    need(all((a['policy'],b['policy'])==tuple(SOURCES) and a['request']==b['request']
             and a['target']==b['target'] and a['start']==b['start'] for a,b in pairs) and
         len({a['request'] for a,b in pairs})==len(pairs),'unmatched request')
    sides = {}
    for key in CORE+EXTRA+LABELS:
        histogram = dict.fromkeys(('neither','TBD_only','Molmo_only','both'),0)
        for a,b in pairs:
            histogram[tuple(histogram)[2*int(a[key])+int(b[key])]] += 1
        sides[key] = histogram
    return sides


def report(docs,pilot):
    need(type(docs) is list and len(docs)==(8 if pilot else 320),'incomplete observations')
    rows = [check(k,r) for k,r in enumerate(docs)]
    panels = {}
    for model in SOURCES:
        subset = [r for r in rows if r['policy']==model]
        panels[model] = dict(all=counts(subset))
        for field in ('target','room'):
            panels[model][field] = {label:counts([r for r in subset if r[field]==label])
                                    for label in sorted({r[field] for r in subset})}
    return dict(plan=locked(),receipts=sha(encode(docs)),pilot_only=pilot,new_queries=0,
                paired=paired(rows),policies=panels,rows=rows)


PILOT = '1da2f007d20302c9da40740fb1e19833ae4334fbe8986d020274914044e43390'
REST = '488e154b753e5ab24ec75f9f2b0381e63fa1fdaf4b2f7ad8facd5ed64596e2bb'
PILOT_CARD = '16c318fe9b6d010b879d5b713b04b28b33f218f741d208fdc8337f2ab390e85c'
FULL_CARD = '7b18007630ccac18daee374aaddca135983f195d12e4a40f1a66a0c604f1a93f'


def evidence(pilot=False):
    docs = read(HERE/'pilot.json.gz', PILOT)
    if not pilot:
        docs.extend(read(HERE/'rest.json.gz', REST))
    return docs


def checked_panel(pilot=False):
    card = report(evidence(pilot), pilot)
    need(sha(encode(card)) == (PILOT_CARD if pilot else FULL_CARD), 'contact audit drift')
    return card


def mismatch(rows):
    """Descriptive cross-tab only. Neither the endpoint nor L is a grip label."""
    def support(items):
        return dict(tapes=len(items), requests=len({r['request'] for r in items}),
                    starts=len({r['start'] for r in items}))
    return dict(strict_without_L=support([r for r in rows if r['strict'] and not r['facing_lift']]),
                L_without_strict=support([r for r in rows if r['facing_lift'] and not r['strict']]))


def display():
    panel = checked_panel()
    for model, group in panel['policies'].items():
        s = group['all']
        print('215 |', model, '| archived single-target motions', s['n'],
              '| B/O/F/L', [s[k] for k in CORE], '| bilateral lifts without L', s['raised_without_facing_lift'],
              '| strict without L', s['strict'] - s['stages']['L']['strict'], '| no rescoring')
    print('215 | 160 shared requests, 40 starts; physical signals, not grip labels or new calls |',
          mismatch(panel['rows']))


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
        card = checked_panel(args.pilot)
        print(sha(encode(card)))
        for model,values in card['policies'].items():
            print(model, values['all'])
            for field in ('target','room'):
                for label,s in values[field].items():
                    print(model, label, {k:v for k,v in s.items() if k!='stages'},
                          'strict without L', s['strict'] - s['stages']['L']['strict'])
        print(card['paired'])
        print(mismatch(card['rows']))
