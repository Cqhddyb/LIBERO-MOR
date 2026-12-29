"""Match original native controls by reset, request, controller, commands and state prefix."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-252-rua-learned-command-fidelity'))
import plan252 as base
from plan252 import encode, need, read, save, sha
import vla_diag_atlas_age as age

ORIGINAL = 'a62e0c0935c58987cfe63a0346d4e545fa19f2495dd9fe60d93d1b3333b1abb4'
REFERENCE = '46438ba277046d16896454d5ad289039ef28e6508a1eb85d5687fd53cb969d1e'
HORIZONS = {'tbd':12,'molmo':10}
MODES = ('external','wrist','eef_y')


def pin(x):
    return sha(encode(x))


def key(parent, mode):
    need(age.valid(parent) and mode in MODES, 'invalid request')
    return pin(dict(schema='atlas-stale-request-v1', clean=parent, channel=mode,
                    captured=age.OLD, delivered=age.AT, queries=1))


def schedule():
    origin,stamp = base.locked()
    refs = read(HERE/'references.json')
    tapes = read(base.HERE/'tapes.json')
    need(stamp==ORIGINAL and pin(refs)==REFERENCE and len(tapes)==len(refs)==126 and
         pin(tapes)==base.TAPES and origin['unchanged']==age.AT-1 and
         (age.OLD,age.AT,age.TICKS)==(61,121,280) and tuple(age.MODES)==MODES, 'changed protocol')
    previous = {r['key'] for name in HORIZONS for _,r in base.source.catalog(name).values()}
    previous.update(k for g in origin['groups'] for row in g['rows'] for k in row['keys'].values())
    previous.update(r['key'] for r in read(HERE.parent/'codex-105-atlas-tbd-missed-observation'/'plan.json')['jobs'])
    jobs = []
    pairs = []
    for pair,g in enumerate(origin['groups']):
        prompt = None
        for side,row in enumerate(g['rows']):
            n = 2*pair+side
            ref,tape = refs[n],tapes[n]
            need(all(tape[k]==ref[k] for k in ('source','slot','prefix','original','states')) and
                 all(age.valid(ref[k]) for k in ('block','later','after')) and ref['source']==tuple(HORIZONS)[side]
                 and row['slot']==ref['slot'] and row['source']==ref['source'], 'wrong source')
            t,proof,m = base.p.task(row['slot'])
            need(t.condition=='clean' and t.goal==g['goal'] and pin(proof)==g['reset'] and m['receipt']==row['physical']
                 and row['parent']==m['parent'] and (prompt is None or t.prompt==prompt), 'unmatched task')
            prompt = t.prompt
            for mode in MODES:
                jobs.append(dict(index=len(jobs),pair=pair,original=row['slot'],source=row['source'],
                                 key=key(row['parent'],mode),mode=mode,parent=row['parent']))
        pairs.append(dict(reset=g['reset'],instruction=sha(prompt.encode()),scene=g['scene'],init=g['init'],
                          goal=g['goal'],room=t.scene.arena))
    keys = {row['key'] for row in jobs}
    need(len(jobs)==len(keys)==378 and not keys&previous and len({p['reset'] for p in pairs})==63,
         'unexpected coverage or repeated key')
    return dict(schema='atlas-matched-sensor-age-v1', originals=ORIGINAL, references=REFERENCE,
                screen=origin['screen'],excluded=origin['excluded'],hz=20,ticks=age.TICKS,horizons=HORIZONS,
                captured=age.OLD,delivered=age.AT,queries=1,starts=pairs,jobs=jobs)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(schedule())==encode(plan),'different or unregistered assignments')
    return plan,pin(plan)


def branch(i):
    need(type(i) is int and 0<=i<378, 'job out of bounds')
    plan,stamp = locked()
    job = plan['jobs'][i]
    trial,proof,parent = base.p.task(job['original'])
    ref = read(HERE/'references.json')[i//3]
    need(job['index']==i and job['pair']==i//6 and job['source']==parent['source']==ref['source'] and
         job['key']==key(parent['parent'],MODES[i%3]) and ref['slot']==job['original'] and
         pin(proof)==plan['starts'][i//6]['reset'],'bad binding')
    return trial,proof,ref,dict(job,plan=stamp)


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    else:
        need(len(sys.argv)==1,'unknown command')
    plan,stamp = locked()
    print('plan',stamp,'pairs',len(plan['starts']),'jobs',len(plan['jobs']))
    print(Counter(row['room'] for row in plan['starts']), Counter(row['goal'] for row in plan['starts']))
