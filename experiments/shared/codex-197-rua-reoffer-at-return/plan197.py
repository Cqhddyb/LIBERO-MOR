"""All 48 endpoints, independent of the upper model's verdict. Do not resend two measured holds."""
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/d) for d in ('codex-196-rua-passive-retention-control','codex-192-rua-learned-return-check')]
import card196 as controls
import rebuild192 as images
from plan192 import bank, encode, molmo, need, read, save, sha, task
import vla_diag_rua_reoffer as host

CONTROL = '5ead442cab7faaecdfa4a5240191544b365b5db2fac55d32447b55a705381593'
FRAMES = ('edbaae32e356b940883f3277760d3d78d14bb8d549f263721492b36b1992af55',
          'cdb929ee57ba434ab401777f581be6b2a123087af859c8a81fd4df376097469d')
SHARDS = 8


@lru_cache(None)
def existing():
    need(sha(encode(controls.check()))==CONTROL,'unverified prior panel')
    return {x['ticket']['slot']:x for ds in controls.load().values() for x in ds}


def schedule():
    source,pin = images.p.locked()
    prior = {x['prefix']['commands']:i for i,x in existing().items()}
    frames = [read(images.p.HERE/f) for f in ('pilot.json','rest.json')]
    need(tuple(sha(encode(d)) for d in frames)==FRAMES and len(source['pairs'])==24,'changed return set')
    anchors,jobs = [],[]
    for i,doc in enumerate(frames[0]+frames[1]):
        rgb = images.verify(i,doc)['rgb']
        t,h,m = task(i)
        job = dict(source=m['source'],label=m['label'],goal=t.goal,parent=m['key'],reset=sha(encode(h)),
                   prefix={k:m[k] for k in ('states','commands','end')},receipt=m['receipt'],rgb=rgb,
                   matched_origin=source['pairs'][i//2]['matched_origin'])
        anchors.append(job)
        z = prior.get(m['commands'])
        if z is not None:
            old,reset,parts,_ = controls.p.branch(z)
            need(encode(h)==encode(reset) and (t.scene_id,t.init)==(old.scene_id,old.init) and
                 parts[0]['parent']==m['key'] and parts[0]['goal']==t.goal and parts[0]['receipt']==m['receipt'] and
                 existing()[z]['prefix']==job['prefix'],'superficial overlap with different anchor')
        for side in host.BRANCHES:
            signature = dict(mode=side,profile=molmo.PROFILE if side=='retry' else controls.p.fixed.PROTOCOL,
                             reset=job['reset'],prefix=job['prefix'],budget=280,chunk=10)
            if side=='retry':
                signature['instruction'] = t.prompt
            jobs.append(dict(index=i,branch=side,key=sha(encode(signature)),reuse=z if side=='hold' else None))
    need(len(anchors)==len({d['prefix']['commands'] for d in anchors})==48 and len({d['key'] for d in jobs})==96
         and {d['index']:d['reuse'] for d in jobs if d['reuse'] is not None}=={25:15,45:19},'unexpected overlap')
    return dict(schema=host.PROTOCOL,roster=pin,prior=CONTROL,profile=molmo.PROFILE,frames=list(FRAMES),
                anchors=anchors,jobs=jobs,wall_ns=host.base.WALL_NS)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()),'changed continuation plan')
    return plan,sha(encode(plan))


def slots(s):
    need(type(s) is int and -1<=s<SHARDS,'bad partition')
    groups = [0] if s==-1 else range(1+s,24,SHARDS)
    return [i for j in groups for i in range(4*j,4*j+4) if locked()[0]['jobs'][i]['reuse'] is None]


def ticket(i):
    doc,pin = locked()
    need(type(i) is int and 0<=i<len(doc['jobs']) and doc['jobs'][i]['reuse'] is None,'already measured or unknown')
    return dict(roster=pin,slot=i,key=doc['jobs'][i]['key'])


def anchor(i):
    plan,_ = locked()
    job = plan['jobs'][i]
    return job,plan['anchors'][job['index']]


def outcome(x,goal):
    # Strict on ONE target. The full monitored-body universe does not depend on goal cardinality.
    end = x['endpoint']
    term = x['process']['terminal']
    need(term['horizon']==560,'short motion')
    ok = end['predicates'][goal] and not term['terminal_contact_steps']
    return dict(strict=ok,supported=ok and end['supported'][goal])


def check(i,d):
    job,m = anchor(i)
    return check_receipt(job,m,ticket(i),d,chunk=10)


def check_receipt(job,m,tag,d,*,chunk,trial=None):
    need(set(d)=={'ticket','wire','physical','clock','prefix','rgb','exclusive_at_end','replay'} and
         encode(d['ticket'])==encode(tag) and d['exclusive_at_end'] is True and
         d['prefix']==m['prefix'] and d['rgb']==m['rgb'],'unmatched boundary')
    wire,x = d['wire'],d['physical']
    host.verify(wire,job['branch'],m['prefix']['commands'],chunk=chunk)
    term = x['process']['terminal']
    need(sha(encode(x))==d['replay'] and wire['commands']==x['commands_sha256'] and x['actuation'] is None and
         all(host.base.valid(x[k]) for k in ('end','states_sha256')) and 'dual' not in x,'changed trial')
    end = x['endpoint']
    cols = end['window']
    need(len(cols)==4 and all(len(col)==10 and set(col)<=set('0123') for col in cols) and
         end==controls.p.components.terminal_readout([[int(c) for c in row] for row in zip(*cols,strict=True)],None) and
         term['goal_maintained'] is end['predicates'][m['goal']],'different endpoint')
    t = task(job['index'])[0] if trial is None else trial
    need(t.goal==m['goal'],'wrong goal for receipt')
    controls.p.components.reoffer_events(t,dict(physical=x))
    flags = outcome(x,t.goal)
    need(flags['strict'] is term['strict'],'different strict criterion')
    c = d['clock']['full']
    need(c['ticks']==560 and abs(c['sim_s']-28)<1e-7 and c['complete_calls']==len(wire['queries'])
         and c['inflight_calls']==0 and 0<=c['blocked_s']==c['request_sum_s']==c['request_union_s']<c['wall_s']
         and (c['blocked_s']>0)==(job['branch']=='retry') and c['blocked_s']<wire['elapsed_ns']/1e9,
         'unbilled retry')
    return flags


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    spec,pin = locked()
    print(pin,[len(slots(s)) for s in range(-1,SHARDS)])
