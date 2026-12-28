"""Timing sensitivity only: reuse the registered DD/SD panel without running any policy."""
import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-188-rua-live-learned-handoff'))
import screened188 as original
from screened188 import encode, need, read, save, sha
from check188 import p, pairs
import vla_diag_rua_budget_parity as api

SCREEN = '0f4039d763f411fc01199c4536ff2b5396683e8e6682d2cf651ef131a7342250'
CUTS = (140,145)
GUARD = 120_000_000_000
LIMITS = [14_000_000_000,28_000_000_000,GUARD]
OMIT = [4,16]
GROUPS = [g for g in range(32) if g not in OMIT]


def design(groups,cut):
    jobs,pin = p.locked()
    items = []
    for g in groups:
        match = [j for j in jobs[4*g:4*g+4] if j['cut']==cut]
        need(len(match)==2 and {j['path'] for j in match}==set(api.PATHS),'incomplete writer pair')
        def fixed(j):
            return {k:v for k,v in j.items() if k not in ('path','key')}
        a,b = match
        need(a['group']==g and fixed(a)==fixed(b) and a['wall_ns']==GUARD and a['ticks']==280 and
             a['chunk']==10 and a['protocol']==p.live.PROTOCOL,'not a matched command window')
        items.append(dict(condition=api.digest([pin,fixed(a)]),first=a['path'],**{j['path']:j['key'] for j in match}))
    return dict(schema=api.VERSION,wall_ns=GUARD,deadlines_ns=LIMITS,ticks=280,cut=cut,chunk=10,pairs=items)


def schedule():
    screened = read(p.HERE/'screened.json')
    need(sha(encode(screened))==SCREEN and screened['omitted_groups']==OMIT and screened['paired_arms']==120
         and screened['quarantined']==[18,64] and screened['roster']==p.locked()[1],'different parent audit')
    return dict(screened=SCREEN,source=p.locked()[1],registered=32,omitted=OMIT,groups=GROUPS,
                pilot={str(k):api.freeze(design([0],k)) for k in CUTS},
                full={str(k):api.freeze(design(GROUPS,k)) for k in CUTS})


@lru_cache(None)
def locked():
    doc = read(HERE/'plan.json')
    need(encode(schedule())==encode(doc),'roster drift')
    return doc,sha(encode(doc))


def input_rows(groups):
    if groups==[0]:
        rows = read(p.HERE/'pilot.json')
        need(sha(encode(rows))==original.res.PILOT and len(rows)==4,'changed pilot')
        return {0:rows}
    need(groups==GROUPS and sha(encode(original.check()))==SCREEN,'wrong complete-case subset')
    all_rows = {d['ticket']['slot']:d for part in original.load().values() for d in part}
    need(set(all_rows)==set(range(128)),'incomplete input')
    return {g:[all_rows[4*g+j] for j in range(4)] for g in groups}


def project(groups,rows,cut):
    plan = design(groups,cut)
    records = []
    for g,pair in zip(groups,plan['pairs'],strict=True):
        comparison = pairs(g,rows[g])
        need(all(comparison[str(cut)].values()),'different packet or physical record')
        arms = {}
        for row in rows[g]:
            w = row['wire']
            if w['cut']!=cut:
                continue
            i = row['ticket']['slot']
            need(i//4==g and row['exclusive_at_end'] is True and w['path'] not in arms,
                 'unknown admission or duplicated ticket')
            arms[w['path']] = dict(condition=pair['condition'],ticket=row['ticket']['key'],admitted=True,
                physical=row['physical'],replay=row['replay'],wire=w,wall_ns=p.locked()[0][i]['wall_ns'])
        records.append(arms)
    return plan,records


def panel(mode,out=None):
    plan,pin = locked()
    need(mode in ('pilot','full'),'unknown population')
    groups = [0] if mode=='pilot' else GROUPS
    rows = input_rows(groups)
    result = dict(roster=pin,source=SCREEN,mode=mode,groups=groups,by_cut={},new_physical=0,new_calls=0)
    if out:
        out.mkdir(parents=True)
    for k in CUTS:
        spec,records = project(groups,rows,k)
        result['by_cut'][str(k)] = api.audit(spec,plan[mode][str(k)],records)
        if out:
            save(out/f'plan-{k}.json',spec)
            save(out/f'records-{k}.json',records)
    return result


def check(mode,write=False,out=None):
    if mode=='full':
        need(encode(panel('pilot'))==encode(read(HERE/'pilot.json')),'missing approved pilot')
    result = panel(mode,out)
    dest = HERE/('pilot.json' if mode=='pilot' else 'card.json')
    if write:
        save(dest,result)
    need(encode(read(dest))==encode(result),'unmatched timing report')
    return result


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=['freeze','pilot','full'])
    ap.add_argument('--out',type=Path)
    ap.add_argument('--write',action='store_true')
    a = ap.parse_args()
    if a.mode=='freeze':
        if a.write:
            save(HERE/'plan.json',schedule())
        print(locked()[1],locked()[0])
    else:
        data = check(**vars(a))
        print(sha(encode(data)))
        for k,d in data['by_cut'].items():
            print(k,d['all'])
