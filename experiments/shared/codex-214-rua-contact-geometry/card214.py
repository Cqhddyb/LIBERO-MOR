"""Match the original dual-finger events before looking at any contact geometry."""
from __future__ import annotations

import argparse
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
S = HERE.parent/'codex-213-atlas-slide-handoff'
C = HERE.parent/'codex-189-atlas-low-robot-witness'
sys.path.insert(0,str(S))
import card213 as old
from card213 import digest, encode, need, read, save, sha, slide
import vla_diag_contact_geometry as geometry
import vla_diag_atlas_low as low

SLIDE = 'ef449dc6cb658995715b525b643202313a2fc90f3752d39ceea26dd91b5795f1'
CARRY = 'e0be75fbc161a3942890abffda9118d58ef17997300ebdda8d4e296f57e68550'
SCHEDULE = '68baf552fe0aab24c2d37267110ceeac06251e2d5e68b14e84920c3117ee98cb'


@lru_cache(None)
def parents():
    s = read(S/'pilot.json.gz',SLIDE)
    need(sha(encode(old.report([s],True))) == '84e7d9a10e3f6d47d4fb88ccc478f8537d28d101d106cd30061e50c8335957c1',
         'slide source mismatch')
    plan, rows = read(C/'plan.json',SCHEDULE), read(C/'rest.json.gz',CARRY)
    selected = [i for i,j in enumerate(plan['jobs']) if j['scene'].split('--')[2] in slide.ITEMS[:2]]
    need(selected == [*range(64,84),*range(128,148)] and len(rows) == 172, 'archived carry controls')
    pairs = [('slide',-1),('slide',0),('carry',64),('slide',1),('slide',2),('slide',3)]
    pairs.extend(('carry',i) for i in selected[1:])
    tasks = []
    for k,(source,i) in enumerate(pairs):
        if source == 'slide':
            j, text = old.job(0,i)
            row = s['arms'][i+1]
            obj = j['goal']//2
            name = j['items'][obj]
            direction = None if i < 0 else slide.GOALS[i][1]
            motion = row['motion']
            horizon = 280
        else:
            j, row = plan['jobs'][i], rows[i-8]
            scene = low.SCENES[j['scene']]
            meta,text = scene.compile(0,j['goal'])
            name = scene.assignments(j['goal'])[0][0]
            direction, obj, horizon = None, 0, 560
            motion = row['physical']
            need(row['replay'] == sha(encode(motion)) and row['ticket'] == dict(index=i, key=j['key'],
                 roster=sha(encode(plan))) and name == scene.a and meta['seed'] == j['seed'], 'carry ticket drift')
        need(sha(text.encode()) == j['bddl'], 'different physical task')
        item = dict(slot=k, source=source, index=i, key=j['key'], task=j['bddl'], target=name, obj=obj,
                    seed=j['seed'], direction=direction, length=horizon, receipt=sha(encode(row)),
                    commands=motion['commands'], states=motion['states'])
        item['observation'] = sha(encode([geometry.VERSION,item]))
        tasks.append((item,j,text,row))
    need(len(tasks) == len({x[0]['key'] for x in tasks}) == 45, 'duplicate parent')
    return tasks


def schedule():
    return dict(schema=geometry.VERSION, frames=280, cut=150, pilot=[0,1,2], jobs=[x[0] for x in parents()])


def locked():
    doc = schedule()
    need(encode(doc) == encode(read(HERE/'plan.json')), 'unexpected schedule')
    return sha(encode(doc))


def check(k,doc):
    j,_,_,r = parents()[k]
    need(set(doc) == {'slot','observation','commands','states','points','samples'} and type(doc['slot']) is int
         and doc['slot'] == k and all(j[n] == doc[n] for n in ('observation','states','commands'))
         and digest(doc['points']) and len(doc['samples']) == 280, 'wrong observation or horizon')
    rows = doc['samples']
    summary = geometry.summarize(rows, directed=j['direction'] is not None, cut=150)
    if j['source'] == 'slide':
        b = j['obj']
        for new,oldrow in zip(rows,r['motion']['signals'],strict=True):
            need(new[0] == oldrow[4*b+2] and int(new[1]>0)+2*int(new[2]>0) == ((oldrow[13] >> (2*b)) & 3),
                 'archived height or fingers disagree')
    else:
        first,lift,_ = r['physical']['events'][0]
        streak = 0
        at = None
        for t,(z,l,right,*rest) in enumerate(rows,1):
            streak = streak+1 if l and right else 0
            if streak >= 3 and z >= 30000:
                at = at or t
        need(first == summary['first3']['bilateral'] and at == lift, 'carry first grasp or lift disagreement')
    return dict(source=j['source'], index=j['index'], target=j['target'], **summary)


def panel(rows):
    names = rows[0]['ticks'].keys()
    need(all(set(r['ticks']) == names for r in rows), 'direction mismatch')
    return dict(tapes=len(rows), ticks={k:sum(r['ticks'][k] for r in rows) for k in names},
                three={k:sum(r['first3'][k] is not None for r in rows) for k in names},
                boundary={k:sum(all(t[0] == k for t in r['boundary']) for r in rows)
                          for k in ('none','aligned','opposed','mixed')},
                both_same_side=sum(all(t[2] for t in r['boundary']) for r in rows) if 'same_side' in names else None)


def report(docs,pilot):
    need(type(docs) is list and len(docs) == (3 if pilot else 45), 'incomplete panel')
    rows = [check(k,doc) for k,doc in enumerate(docs)]
    pushes = [x for x in rows if x['source']=='slide' and x['index']>=0]
    carry = [x for x in rows if x['source']=='carry']
    sides = {name:panel(g) for name in slide.ITEMS[:2] if (g:=[r for r in carry if r['target']==name])}
    return dict(plan=locked(), pilot_only=pilot, decisions=0, receipts=sha(encode(docs)), idle=panel(rows[:1]),
                pushes=panel(pushes), carry=panel(carry), carry_by_item=sides, rows=rows)


PILOT = 'a52147edaa8b0ce4001c46988a0039378401e6fe30aaea2e1c558ceb9b675ad8'
REST = '1f87cb542a0d53be8820cf56a21fe8a14597b489fbc0e4ee36b2bee61d769e91'
FULL_CARD = 'd845daa46055818fcd2e9be9209c1fac55a8d7cd3a9ae857bb68258c17b0b5b4'


def checked_panel(pilot=False):
    docs = read(HERE/'pilot.json.gz',PILOT)
    if not pilot:
        docs.extend(read(HERE/'rest.json.gz',REST))
    result = report(docs,pilot)
    pin = 'f3aa4313eaf2da1f476ec8f32d438535f35e9353f6505bda8ecbbe06e37bb514' if pilot else FULL_CARD
    need(sha(encode(result))==pin, 'archived geometry summary drift')
    return result


def display():
    result = checked_panel()
    pilot = old.report([read(S/'pilot.json.gz',SLIDE)],True)
    print('213 | stopped transport pilot | returned incl. idle',pilot['grants_returned'],
          '| active hand-backs touching across cut',pilot['counts']['contact_across_return'],
          '| released endpoints',pilot['counts']['terminal'],'| strict',pilot['counts']['strict'],
          '| no policy score')
    for label in ('idle','pushes','carry'):
        view = result[label]
        ticks = view['ticks']
        print('214 |',label,'| archived tapes',view['tapes'],'| bilateral ticks',ticks['bilateral'],
              '| same-side push geometry',ticks.get('same_side'),'| inward facing',ticks['facing'],
              '| inward facing and raised',ticks['facing_lift'],'| geometry only')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_mutually_exclusive_group()
    sub.add_argument('--freeze', action='store_true')
    sub.add_argument('--pilot', action='store_true')
    a = ap.parse_args()
    if a.freeze:
        save(HERE/'plan.json',schedule())
        print(locked())
    else:
        card = checked_panel(a.pilot)
        print('digest',sha(encode(card)))
        for label in ('idle','pushes','carry','carry_by_item'):
            print(label,card[label])
