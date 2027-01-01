"""Compare two independently verified paths at every block, without rewarding mere hand-backs."""
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fit478 import HERE, STAGES, carry, check, digest, canonical, label, need, source, valid


def verify_fit(p, fit, cat):
    need(set(fit)=={'training','config','heads','templates','views'} and fit['training']==digest(p) and
         len(fit['heads'])==16 and len(fit['templates'])==4 and valid(fit['config']) and
         len(set(fit['heads']+fit['templates']))==20 and all(valid(k) for k in fit['heads']+fit['templates']),
         'wrong or ambiguous library')
    need(not {c['commands'] for d in p['development'] for c in d['controls']}&set(fit['heads']), 'verbatim tape')
    seen = {k for s in cat['starts'] for k in (s['screen']['start']['reset'],s['screen']['rgb']['agentview'])}
    for dev,v in zip(p['development'],fit['views'],strict=True):
        need(set(v)=={'key','screen','front','reset'} and all(map(valid,v.values())) and
             v['key']==dev['view'] and not {v['front'],v['reset']}&seen, 'wrong or reused development view')
        seen.update([v['front'],v['reset']])


def release(cat, fit, phase, previous=None):
    p = check(cat)
    verify_fit(p,fit,cat)
    need((phase=='pilot' and previous is None) or (phase=='rest' and valid(previous)), 'bad phase transition')
    groups = [f'475-{i:02d}' for i in STAGES[phase]]
    direct,hybrid = [source(HERE/k) for k in ('direct478.py','hybrid478.py')]
    plans = {route:carry.freeze(cat,groups,upper,skill,fit['config'],10) for route,upper,skill in
             [('direct',direct,None),('hybrid',hybrid,direct)]}
    need(len({j['key'] for plan in plans.values() for j in plan['jobs']})==16,'overlapping paths')
    return dict(phase=phase,fit=digest(fit),previous=previous,plans=plans,
                order=['direct','hybrid'] if phase=='pilot' else ['hybrid','direct'],reader=source(Path(__file__)))


def physical(u, mode):
    trace = u['trace']
    writers = ['direct']*28 if mode=='direct' else ['skill']*14+['direct']*14
    need([b['writer'] for b in trace['blocks']]==writers,'different transfer program')
    return dict(signals=u['record']['signals'], blocks=u['blocks'],
                packets=[b['packet'] for b in trace['blocks']], view=u['first']['observed'],
                **{k:trace[k] for k in ('commands','states','raw','screen')})


def compare_pair(fit, s, role, a, b):
    x,y = physical(a,'direct'), physical(b,'hybrid')
    need(canonical(x)==canonical(y),'paired input, command, contact, state or judge signal mismatch')
    pair, correct_slot = label(s)
    heads = fit['heads']
    need(x['commands'] in heads,'unknown proposal')
    flat = heads.index(x['commands'])
    need(flat//8==pair and flat%4==role, 'wrong pair or direction from fixed grammar')
    slot = flat//4%2
    return dict(start=s['index'],role=role,slot=slot,correct=slot==correct_slot,physical=digest(x))


def audit(cat,fit,registration,evidence,seals):
    need(canonical(registration)==canonical(release(cat,fit,registration['phase'],registration['previous'])) and
         set(evidence)==set(seals)=={'direct','hybrid'},'wrong matched batch')
    starts = {s['id']:s for s in cat['starts']}
    reports = {k:carry.verify(cat,p,digest(p),evidence[k],seals[k]) for k,p in registration['plans'].items()}
    pairs = []
    for a,b,g,h in zip(evidence['direct']['units'],evidence['hybrid']['units'],
                       reports['direct']['rows'],reports['hybrid']['rows'],strict=True):
        need(g['quartet']==h['quartet'] and g['role']==h['role'] and g['grade']==h['grade'] and
             not g['handbacks'] and len(h['handbacks'])==14 and h['handbacks'][-1]['next']=='direct' and
             h['handbacks'][-1]['end']==140, 'wrong handoff or grade')
        row = compare_pair(fit,starts[g['quartet']],g['role'],a,b)
        pairs.append(row)
    for i in STAGES[registration['phase']]:
        scope = [r for r in pairs if r['start']==i]
        need(len(scope)==4 and len({r['slot'] for r in scope})==1,'same view changed layout across instructions')
    return dict(release=digest(registration),seals=seals,pairs=pairs,
                reports={k:digest(v) for k,v in reports.items()}),reports


def summary(accepted):
    need(1<=len(accepted)<=2,'need one or two complete phases')
    rows = [r for proof,_ in accepted for r in proof['pairs']]
    expected = [(i,j) for part in list(STAGES.values())[:len(accepted)] for i in part for j in range(4)]
    need([(r['start'],r['role']) for r in rows]==expected, 'incomplete or repeated scope')
    transport, outcomes = {}, {}
    for name in ('direct','hybrid'):
        times = Counter()
        records = []
        for _,reports in accepted:
            records.extend(reports[name]['rows'])
            times.update(reports[name]['transport'])
        transport[name] = dict(times)
        outcomes[name] = carry.summarize(records)
        need(times['episodes']==times['replays']==len(records)==len(rows) and
             times['ticks']==280*len(rows) and times['captures']==56*len(rows),'wrong paired totals')
    groups = [r for r in rows if r['role']==0]
    return dict(matched_requests=len(rows),starts=len(groups),correct_layout=sum(r['correct'] for r in groups),
                correct_layout_requests=sum(r['correct'] for r in rows),actual_episodes=len(rows)*2,
                phases=[digest(x) for x,_ in accepted],transport=transport,outcomes=outcomes,
                distinct_controllers=1,online_pace=None)
