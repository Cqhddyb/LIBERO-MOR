"""Compute the reference ledger without simulating or asking a worker."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-216-rua-revise-slide'))
import card216 as old
from card216 import encode, need, read, save, sha, slide, task
import vla_diag_rua_push_query as panel

PILOT = '4bd31ff07a6f351ff37a0da05c4eb9a4abf7dda971096d5cdbb52395463b80d9'
BRANCHES = ('keep','flush')
ARMS = tuple((g,b) for g in range(4) for b in BRANCHES)


def job(i,g,b):
    need(b in BRANCHES,'not a reference branch')
    meta,text = panel.generate(i,g)
    events = [[0,meta['instruction']]]
    if b=='flush':
        events.append([task.CUT,task.STOP])
    return dict(meta,arm=g,branch=b,updates=events,key=sha(encode(['reference',meta['request'],b,events]))),text


def schedule():
    rows = [job(i,g,'keep')[0] for i in range(len(panel.STARTS)) for g in range(4)]
    earlier = [spec(i,g)[0] for spec,starts in ((slide.generate,slide.STARTS),(task.generate,task.STARTS))
               for i in range(len(starts)) for g in range(4)]
    keys = [job(i,*a)[0]['key'] for i in range(len(panel.STARTS)) for a in ARMS]
    for field,n in (('bddl',64),('request',64),('seed',16)):
        seen = {r[field] for r in rows}
        need(len(seen)==n and seen.isdisjoint(r[field] for r in earlier),'duplicate '+field)
    need(len(set(keys))==128 and len({r['graph'] for r in rows})==8,'duplicate keys or graph drift')
    return dict(schema=panel.VERSION,keys=keys,starts=list(map(list,panel.STARTS)),
                instructions=[panel.question(w) for w in (0,1)],goals=list(map(list,slide.GOALS)),
                requests=[r['request'] for r in rows],hz=20,budget=slide.TICKS,wall_ns=slide.WALL_NS,
                pilot=[0,1],cut=task.CUT,skill=[131,150],controls=list(BRANCHES),judge=task.VERSION)


@lru_cache(None)
def locked():
    plan = schedule()
    need(encode(read(HERE/'plan.json'))==encode(plan),'roster changed')
    return sha(encode(plan))


@lru_cache(None)
def historical():
    a = read(old.HERE.parent/'codex-213-atlas-slide-handoff'/'pilot.json.gz',
             'ef449dc6cb658995715b525b643202313a2fc90f3752d39ceea26dd91b5795f1')
    b = read(old.HERE/'pilot.json.gz',old.PILOT)
    c = read(old.HERE/'rest.json.gz','f15d8f563cc78593b01499ce022ab0a3429c0e9ed86bbd4d29a45642bb95bf75')
    return {r['screen']['reset'] for r in [a,b,*c]}


def compare(a,b):
    need(a['prefixes'][0]==b['prefixes'][0] and a['prefixes'][1][1]!=b['prefixes'][1][1]
         and all(a[k][:task.CUT]==b[k][:task.CUT] for k in ('signals','contacts')),
         'different histories or no intervention')


def group(i,doc):
    need(set(doc)=={'plan','index','screen','arms'} and type(doc['index']) is int and doc['index']==i and
         doc['plan']==locked() and type(doc['arms']) is list,'swapped start')
    screen = doc['screen']
    passed = old.screen(screen)
    need(screen['reset'] not in historical() and len(doc['arms'])==(len(ARMS) if passed else 0),'reset or gap')
    if not passed:
        return []
    scores = [old.check(job(i,*a)[0],r,screen) for a,r in zip(ARMS,doc['arms'],strict=True)]
    rows = []
    for g in range(4):
        keep,stop = scores[2*g:2*g+2]
        first,second = [d['motion'] for d in doc['arms'][2*g:2*g+2]]
        compare(first,second)
        need(keep['opportunity']==stop['opportunity'],'outcome-dependent eligibility')
        violation = panel.violations(first['signals'],g)
        need(not violation or not stop['stop_strict'],'prior violation passed')
        rows.append(dict(start=i,goal=g,opportunity=stop['opportunity'],contact=stop['contact_at_cut'],
                         violation=violation,keep=keep['keep_strict'],withdraw=stop['stop_strict'],
                         keep_tolerant=keep['keep_tolerant'],withdraw_tolerant=stop['stop_tolerant']))
    return rows


def report(docs,pilot):
    need(type(docs) is list and len(docs)==(2 if pilot else 16),'partial group census')
    rows = [r for i,d in enumerate(docs) for r in group(i,d)]
    need(len({d['screen']['reset'] for d in docs})==len(docs),'repeated initial state')
    passed = all(any(r['opportunity'] for r in rows if r['start']==i) for i in (0,1))
    need(pilot or passed,'pilot not admitted')
    return dict(plan=locked(),pilot_passed=passed,groups=len(docs),exclusions=[d['index'] for d in docs if not d['arms']],
                receipts=sha(encode(docs)),controls=2*len(rows),prefixes=len(rows),calls=0,
                counts={k:sum(r[k] is True for r in rows) for k in ('opportunity','contact','keep','withdraw',
                        'keep_tolerant','withdraw_tolerant')},
                already_out=sum(bool(r['violation']) and r['opportunity'] for r in rows),rows=rows)


def load(pilot=False):
    docs = read(HERE/'reference-pilot.json.gz',PILOT)
    if not pilot:
        docs += read(HERE/'reference-rest.json.gz','a9ea451ab7c5be96131bc2fc876dbe07d12e0ba3882d68dbd97250d50a70786f')
    result = report(docs,pilot)
    return docs,result


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
        print(locked(),len(historical()))
    else:
        need(sys.argv[1:] in ([],['--pilot']),'unknown mode')
        _,card = load(bool(sys.argv[1:]))
        print(sha(encode(card)),{k:v for k,v in card.items() if k!='rows'})
