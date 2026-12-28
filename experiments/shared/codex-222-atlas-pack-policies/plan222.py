"""Bind the entire witnessed packing panel to two native policy profiles, not to their results."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/name) for name in ('codex-191-atlas-low-second-policy',
                                                   'codex-221-atlas-shared-receiver')]
import plan191 as second
from plan191 import first, encode, need, read, save, sha
from plan190 import bank, controls, g, low
import card221 as source
from card221 import pack

WITNESS = 'a6213fc1d1dd89894b1e51c8a29f7ff960be5c1b9c07a49ae3de3ff1868539f7'
POLICIES = ('molmo','tbd')
STEPS = 560
SHARDS = 6
PILOT = (0,17)


def key(meta,identity):
    # Same namespace as clean split-goal trials. The new goal has its own BDDL and prompt.
    return bank.sha(bank.canonical(dict(protocol='atlas-dual-lockstep-v1',bddl=meta['bddl_sha256'],
        start=meta['start_id'],seed=meta['seed'],condition='clean',prompt=meta['instruction'],
        **identity,budget=STEPS,control_hz=20)))


def schedule():
    witness = source.check()
    need(sha(encode(witness))==WITNESS,'changed witnesses')
    old = [first.locked(),second.locked()]
    need([x[1] for x in old]==[second.FIRST,'b976dd4d431b7a2c7e20cba576b289915409ac9e9a5d198f9c37f6a931cf6851']
         and old[0][0]['starts']==old[1][0]['starts'],'changed comparison starts')
    profiles = {name:dict(prior=pin,**{k:doc[k] for k in ('profile','identity','horizon')})
                for name,(doc,pin) in zip(POLICIES,old,strict=True)}
    previous = {x['slot']:i for i,x in enumerate(old[0][0]['starts'])}
    cpu,egl = controls.r.source.evidence()
    views = {row['slot']:row['branches'][0]['rgb'] for row in egl['rows']}
    rows = []
    for i in witness['summary']['accepted']:
        j = source.run.job(i)
        k = j['slot']
        s = g.scene(k)
        m,_ = source.plan.compile_job(k)
        state = cpu['rows'][k]['branches'][0]['state']
        proof = dict(slot=k,scene=s.id,start=m['start_id'],seed=m['seed'],offset=g.WORLD[s.arena][2],
                     trace=state['trace'],end=state['end'],rgb=views[k])
        need(k in egl['passed'] and len(set(views[k].values()))==2 and
             all(j[f]==proof[f] for f in ('start','seed','trace','end','scene','slot')) and
             j['request']==m['request_id'] and j['bddl']==m['bddl_sha256'] and j['semantic']==m['semantic_id'],
             'unmatched handover')
        if k in previous:
            need(proof==old[0][0]['starts'][previous[k]],'different previous observations')
        rows.append(dict(index=i,proof=proof,prior_start=previous.get(k),witness=j['key'],request=j['request'],
                         semantic=j['semantic'],bddl=j['bddl'],keys={p:key(m,profiles[p]['identity']) for p in POLICIES}))
    prior_keys = {x for doc,_ in old for x in doc['keys']}
    for doc,old_pin in old:
        for k in range(len(doc['keys'])):
            t,_,_ = first.branch((doc,old_pin),k)
            if t.budget==STEPS:
                need(key(t.scene.compile(t.init,t.goal)[0],doc['identity'])==doc['keys'][k],'historical key namespace drift')
    fresh = {x for row in rows for x in row['keys'].values()}
    for field in ('index','request','bddl','witness'):
        need(len({r[field] for r in rows})==len(rows)==74,'duplicate '+field)
    need(len(fresh)==148 and len(prior_keys)==480 and not fresh&prior_keys and
         len({r['semantic'] for r in rows})==58 and len({r['proof']['end'] for r in rows})==74 and
         len({r['prior_start'] for r in rows if r['prior_start'] is not None})==32 and
         tuple(next(r['index'] for r in rows if (r['prior_start'] is None)==new) for new in (False,True))==PILOT,
         'prior trial collision, selection or confirmation mismatch')
    return dict(schema='atlas-pack-native-v1',witness=WITNESS,assets=first.ASSETS,profiles=profiles,
                ticks=STEPS,hz=20,pilot=list(PILOT),shards=SHARDS,jobs=rows)


@lru_cache(None)
def locked():
    d = read(HERE/'plan.json')
    need(encode(schedule())==encode(d),'different plan')
    return d,sha(encode(d))


def ids(plan,shard):
    need(type(shard) is int and -1<=shard<SHARDS,'unknown shard')
    if shard<0:
        return list(PILOT)
    return [j['index'] for j in plan['jobs'] if j['index'] not in PILOT][shard::SHARDS]


def branch(roster,name,i):
    doc,pin = roster
    need(name in POLICIES and type(i) is int,'invalid policy or row')
    row = next((j for j in doc['jobs'] if j['index']==i),None)
    need(row is not None,'no physical witness')
    profile = doc['profiles'][name]
    s = pack.scene(row['proof']['scene'])
    meta,_ = s.compile()
    need(meta['request_id']==row['request'] and meta['bddl_sha256']==row['bddl'] and
         key(meta,profile['identity'])==row['keys'][name],'different request')
    return s,row,dict(index=i,policy=name,key=row['keys'][name],roster=pin,profile=profile['profile'],
                      proof=sha(encode(row['proof'])))


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    doc,pin = locked()
    print(pin,len(doc['jobs']),[len(ids(doc,s)) for s in range(-1,SHARDS)])
    print([(i,branch((doc,pin),'tbd',i)[0].id) for i in PILOT])
