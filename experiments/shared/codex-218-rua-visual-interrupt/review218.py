"""Cross the selected package and the observed skill; no credit for fallback actions."""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import sys

import card218 as ref
from card218 import HERE, encode, need, read, save, sha, panel, task
import infer218 as worker
import vla_diag_rua_live_push as api

REFERENCE = '67234ba4a1d67e649921e29b15120a6344f19ea98cd9547c06ec8742315b38e9'
PILOT = '138694a6c8b350a1c43eb47cab05375ea9a3351352f8cb098ef4d118831f2b35'


def pin(d):
    return sha(encode(d))


@lru_cache(None)
def references():
    docs,card = ref.load()
    need(pin(card)==REFERENCE,'different physical reference')
    return docs,card


def roster():
    docs,card = references()
    profile = worker.profile()
    rows = []
    for r in card['rows']:
        i,g = r['start'],r['goal']
        anchor = docs[i]['arms'][2*g]['motion']['prefixes'][0]
        for w in (0,1):
            prompt = sha(panel.question(w).encode())
            key = pin([api.VERSION,REFERENCE,pin(profile),i,g,anchor,prompt])
            rows.append(dict(start=i,goal=g,want=w,key=key))
    need(len(set(r['key'] for r in rows))==len(rows)==card['controls'],'repeated trial')
    return dict(schema=api.VERSION,reference=REFERENCE,worker=profile,inputs=['text','rgb'],
                cameras=list(api.RGB),renderer='mesa-llvmpipe-visual-no-sites',cache='episode-tick-profile-camera',
                pilot=[r for r in rows if r['start']<2],rest=[r for r in rows if r['start']>=2])


@lru_cache(None)
def locked():
    record = read(HERE/'live-plan.json')
    need(encode(roster())==encode(record),'live assignments changed')
    return record


def validate_call(c,stage,key,prompt,payload,answer):
    need(set(c)==set('stage question prompt response packet answer input_tokens tokens local_ns'.split()) and
         type(c['stage']) is int and (c['stage'],c['question'],c['prompt'],c['packet'],c['answer'])==
         (stage,key,sha(prompt.encode()),payload,answer) and ref.old.digest(c['response']) and
         all(type(c[k]) is int and c[k]>0 for k in ('input_tokens','tokens','local_ns')) and
         c['tokens']<=worker.LIMITS[stage],'wrong inference receipt')


def gate(data):
    spec = locked()['worker']
    need(set(data)=={'profile','checks'} and encode(data['profile'])==encode(spec) and
         type(data['checks']) is list and len(data['checks'])==2,'wrong settings')
    packet = worker.base.synthetic()
    stage,key,text,_ = worker.unpack(packet)
    for r in data['checks']:
        need(r['answer'] in (*worker.base.WORDS[0],'INVALID'),'wrong synthetic response')
        validate_call(r,stage,key,text,sha(packet),r['answer'])
    stable = [pin({k:v for k,v in r.items() if k!='local_ns'}) for r in data['checks']]
    need(stable[0]==stable[1],'unstable worker')
    return stable[0]


def validate(trial,row):
    need(set(row)=={'key','reset','motion','host','call','sim_us'} and row['key']==trial['key'],'unknown run')
    i,g,w = (trial[k] for k in ('start','goal','want'))
    source = references()[0][i]
    h,c = row['host'],row['call']
    need(set(h)==set('question packet views answer branch wait_ns sensor_ns reads captures hits wall_ns grant '
                     'spent_rejected origins requested'.split()),'wrong host evidence')
    text = panel.question(w)
    key = api.identity(text,h['views'])
    need(h['views'][0]!=h['views'][1] and h['question']==key and ref.old.digest(h['packet']),'unbound input')
    branch = panel.choice(h['answer'])
    validate_call(c,2,key,text,h['packet'],h['answer'])
    need(all(type(h[k]) is int and h[k]>0 for k in ('wait_ns','sensor_ns','wall_ns','reads','captures','hits'))
         and c['local_ns']<=h['wait_ns'] and h['wait_ns']+h['sensor_ns']<h['wall_ns']<api.WALL and
         (h['reads'],h['captures'],h['hits'])==(4,2,2),'overlap or bad cache')
    used = api.revision.recount(row['key'],api.schedules(w),h['origins'],api.TICKS)
    need(used['stale_ticks']==0 and used['first_current']==[1,151] and
         [(a,b) for a,b,_ in h['origins']]==[(t+1,min(t+20,stop)) for lo,stop in
            ((0,130),(130,150),(150,280)) for t in range(lo,stop,20)],'stale or unsplit')
    arms = source['arms'][2*g:2*g+2]
    refarm = arms[ref.BRANCHES.index(branch)]
    chosen = refarm['motion']
    # The origin stamps differ between control and live sessions. Bind physical channels only.
    physical = {k:v for k,v in chosen.items() if k!='origins'}
    need(h['branch']==branch and encode(h['grant'])==encode(refarm['grant']) and h['spent_rejected'] is True
         and row['motion']==pin(physical) and h['requested']==chosen['prefixes'][-1][1] and
         row['reset']==source['screen']['reset'] and type(row['sim_us']) is int and row['sim_us']==14000000,
         'unmatched live execution')
    correct = panel.intent(g,w)
    wanted = panel.choice(correct)
    target = arms[ref.BRANCHES.index(wanted)]['motion']
    def judge(m):
        return task.score(m['signals'],m['contacts'],g)
    score,ctrl = judge(chosen),judge(target)
    stop = wanted=='flush'
    possible = not stop or score['opportunity']
    name = 'stop' if stop else 'keep'
    success = score[name+'_strict']
    ceiling = ctrl[name+'_strict']
    hit = h['answer']==correct
    need((success is not None)==(ceiling is not None)==possible,'non-comparable availability')
    return dict(start=i,goal=g,want=w,truth=correct,answer=h['answer'],correct=hit,eligible=possible,
                contact=score['contact_at_cut'],opportunity=score['opportunity'],
                prior_violation=panel.violations(chosen['signals'],g),strict=success,reference=ceiling,
                tolerant=score[name+'_tolerant'],query=key,views=h['views'],
                timing=[h['wall_ns'],h['wait_ns'],h['sensor_ns'],c['local_ns']])


def counts(rows):
    ok = [r for r in rows if r['eligible']]
    return dict(n=len(rows),valid=sum(r['answer']!='INVALID' for r in rows),answers=dict(Counter(r['answer'] for r in rows)),
                correct=sum(r['correct'] for r in rows),eligible=len(ok),reference=sum(r['reference'] for r in ok),
                selection_missed=sum(r['reference'] and not r['correct'] for r in ok),
                right_but_failed=sum(not r['reference'] and r['correct'] for r in ok),
                right_and_strict=sum(r['strict'] and r['correct'] for r in ok),
                right_and_tolerant=sum(r['tolerant'] and r['correct'] for r in ok),
                wrong_but_strict=sum(r['strict'] and not r['correct'] for r in ok),
                wrong_and_reference_failed=sum(not r['reference'] and not r['correct'] for r in ok))


def crossed(rows):
    grid = {(r['start'],r['goal'],r['want']):r for r in rows}
    starts = sorted({i for i,g,w in grid})
    need(len(grid)==len(rows)==8*len(starts),'incomplete cross')
    pictures = [grid[i,g,0]['views'] for i in starts for g in range(4)]
    need(len(set(r['query'] for r in rows))==len(rows) and len(set(map(tuple,pictures)))==len(pictures)
         and all(grid[i,g,0]['views']==grid[i,g,1]['views'] for i in starts for g in range(4)),
         'repeated payload or unmatched cameras')
    def joint(cells):
        return dict(n=len(cells),correct=sum(all(r['correct'] for r in cell) for cell in cells),
                    contact_n=sum(all(r['contact'] for r in cell) for cell in cells),
                    contact_correct=sum(all(r['contact'] and r['correct'] for r in cell) for cell in cells),
                    opportunity_n=sum(all(r['opportunity'] for r in cell) for cell in cells),
                    opportunity_correct=sum(all(r['opportunity'] and r['correct'] for r in cell) for cell in cells))
    swaps = [[grid[i,g,w] for w in (0,1)] for i in starts for g in range(4)]
    images = [[grid[i,2*j+d,w] for j in (0,1)] for i in starts for d in (0,1) for w in (0,1)]
    def four(i,d):
        return [grid[i,2*j+d,w] for j in (0,1) for w in (0,1)]
    return dict(goals=joint(swaps),active_skill=joint(images),
                four=joint([four(i,d) for i in starts for d in (0,1)]),
                eight=joint([four(i,d)+four(i+1,d) for i in starts if i%2==0 and i+1 in starts for d in (0,1)]))


def card(batches,pilot):
    parts = ['pilot'] if pilot else ['pilot','rest']
    need(len(parts)==len(batches),'incomplete phase')
    plan = locked()
    rows,checks = [],[]
    for part,batch in zip(parts,batches,strict=True):
        need(set(batch)=={'plan','phase','rows','gate'} and batch['plan']==pin(plan) and batch['phase']==part and
             type(batch['rows']) is list and len(batch['rows'])==len(plan[part]),'wrong stage')
        checks.append(gate(batch['gate']))
        rows.extend(validate(trial,row) for trial,row in zip(plan[part],batch['rows'],strict=True))
    need(len(set(checks))==1,'calibration changed')
    return dict(plan=pin(plan),receipts=pin(batches),pilot=pilot,calls=len(rows),warm_and_checks=4*len(parts),
                handbacks=len(rows),unique_prefixes=len(rows)//2,contact=sum(r['contact'] for r in rows)//2,
                opportunities=sum(r['opportunity'] for r in rows)//2,
                opportunities_already_out=sum(bool(r['prior_violation']) and r['opportunity'] for r in rows)//2,
                overall=counts(rows),crossed=crossed(rows),
                by_intent={k:counts([r for r in rows if r['truth']==k]) for k in panel.MENU},
                by_want={k:counts([r for r in rows if r['want']==n]) for n,k in enumerate(('box','can'))},
                by_active={k:counts([r for r in rows if r['goal']//2==n]) for n,k in enumerate(('box','can'))},
                sim_us=len(rows)*14000000,clocks_ns=dict(zip(('wall','blocked','sensor','model'),
                     map(sum,zip(*(r['timing'] for r in rows))),strict=True)))


def verify(pilot=False):
    batches = [read(HERE/'live-pilot.json.gz',PILOT)]
    if not pilot:
        batches.append(read(HERE/'live-rest.json.gz','b78c0a55fd4c0c57b5aa9c1f10f7aca9b97138ec6983ff1c20705def63cebae4'))
    return card(batches,pilot)


def display():
    doc = verify()
    print('218 | live lockstep, two images, fixed privileged skills |',doc['calls'],'responses |',doc['crossed'])
    print('218 | eligible incl. prior violations, not autonomous manipulation |',doc['by_intent'])


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'live-plan.json',roster())
        print(pin(locked()))
    else:
        need(sys.argv[1:] in ([],['--pilot']),'unknown mode')
        result = verify(bool(sys.argv[1:]))
        print(pin(result),result)
