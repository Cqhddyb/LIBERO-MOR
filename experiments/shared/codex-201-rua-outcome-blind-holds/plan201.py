"""Assign one request per start from pre-run inventories before joining any results."""
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-199-rua-crossover-retry'))
import plan199 as crossover
from plan199 import encode, host, images, need, old, read, save, sha

source = images.p
ROOMS = ('main','kitchen','living','study')
GOALS = ('ap','ar','bp','br')
POLICIES = ('tbd','molmo')
SHARDS = 9


def allocate(left,right):
    """Inputs are (scene, init, assignment) triples, not scores or receipt contents."""
    need(len(left)==len(set(left))==272 and len(right)==len(set(right))==304 and set(left)<=set(right),
         'unmatched or repeated requests')
    groups = defaultdict(set)
    for scene,i,g in left:
        groups[scene,i].add(g)
    need(len(groups)==68 and all(choices==set(GOALS) for choices in groups.values()),'incomplete start')
    def order(k):
        scene,i = k
        room = source.bank.SCENES[scene].arena
        return ROOMS.index(room),sha(encode(['codex-201',scene,i]))
    return [(scene,i,GOALS[j%4]) for j,(scene,i) in enumerate(sorted(groups,key=order))]


def inventories():
    left = [(d['scene'],d['init'],d['goal']) for d in source.tbd.locked()[0]['jobs'] if d['budget']==280]
    right = [(t.scene_id,t.init,t.goal) for _,(t,h,_) in source.molmo.locked()[1] if h==280]
    return left,right


def hold_key(m):
    return sha(encode(dict(mode='hold',profile=old.controls.p.fixed.PROTOCOL,reset=m['reset'],
                           prefix=m['prefix'],budget=280,chunk=10)))


def entry(pair,policy,previous,holds):
    scene,init,goal = pair
    reset,m = source.catalog(policy)[pair]
    t,h,key = source.branch(policy,m['slot'])
    need(encode(h)==encode(reset) and (t.scene_id,t.init,t.goal)==pair and key==m['key'],'wrong start or target')
    row = dict(scene=scene,init=init,goal=goal,room=t.scene.arena,reset=sha(encode(h)),source=policy,
               parent=key,slot=m['slot'],receipt=m['receipt'],prefix={k:m[k] for k in ('commands','states','end')},
               initial=m['label'],prior_return=previous.get(m['commands']),prior_hold=holds.get(m['commands']))
    row['hold'] = hold_key(row)
    j,z = row['prior_return'],row['prior_hold']
    if j is not None:
        anchor = old.locked()[0]['anchors'][j]
        need(2*j not in crossover.prior.OMIT and all(anchor[k]==row[k] for k in
             ('reset','parent','receipt','prefix','source','goal')) and old.anchor(2*j)[0]['key']==row['hold'] and
             crossover.anchor(j)[0]['parent']==row['receipt'],'previous crossover mismatched or quarantined')
    if z is not None:
        prior,proof,parts,_ = old.controls.p.branch(z)
        need((prior.scene_id,prior.init)==(scene,init) and encode(h)==encode(proof) and
             all(parts[0][k]==row[k] for k in ('parent','receipt','goal')) and old.existing()[z]['prefix']==row['prefix'],
             'previous hold not on the same motion')
    need(j is None or z is None,'one hold referenced twice')
    return row


def schedule():
    # No call to catalog or any outcome-based selection before this assignment.
    assigned = allocate(*inventories())
    original = old.locked()[0]
    previous = {m['prefix']['commands']:j for j,m in enumerate(original['anchors'])}
    holds = {v['prefix']['commands']:k for k,v in old.existing().items()}
    rows = [entry(pair,s,previous,holds) for pair in assigned for s in POLICIES]
    need(all(len({m[k] for m in rows})==136 for k in ('hold','parent','receipt')) and
         len({m['prefix']['commands'] for m in rows})==136 and
         all(a['reset']==b['reset'] and a['goal']==b['goal'] for a,b in zip(rows[::2],rows[1::2],strict=True)),
         'duplicated history or unmatched pair')
    need(all(m['prior_return'] is None and m['prior_hold'] is None for m in rows[:2]),'pilot is not entirely new')
    return dict(schema='rua-outcome-independent-holds-v1',assignment=sha(encode(assigned)),cards=source.PINS,
                previous=crossover.AUDIT,crossover=crossover.locked()[1],hold_control=old.CONTROL,
                wall_ns=host.base.WALL_NS,anchors=rows)


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()),'assignment or evidence changed')
    return plan,sha(encode(plan))


def anchor(i):
    need(type(i) is int and 0<=i<136,'invalid return index')
    return locked()[0]['anchors'][i]


def task(i):
    m = anchor(i)
    t,h,key = source.branch(m['source'],m['slot'])
    need(m['parent']==key and sha(encode(h))==m['reset'] and (t.scene_id,t.init,t.goal)==(m['scene'],m['init'],m['goal']),
         'unbound handover')
    return t,h,m


def slots(shard):
    need(type(shard) is int and -1<=shard<SHARDS,'unknown shard')
    fresh = [i for i in range(0,136,2) if anchor(i)['prior_return'] is None]
    groups = fresh[:1] if shard<0 else fresh[1+shard::SHARDS]
    return [j for i in groups for j in (i,i+1)]


def ticket(i):
    m = anchor(i)
    need(m['prior_return'] is None,'both views and hold already exist')
    sensor = m['prior_hold'] is not None
    key = sha(encode(['views-only-201',m['receipt']])) if sensor else m['hold']
    return dict(roster=locked()[1],slot=i,key=key,mode='views_only' if sensor else 'hold')


def check(i,doc):
    m = anchor(i)
    tag = ticket(i)
    need(encode(doc['ticket'])==encode(tag) and doc['exclusive_at_end'] is True and doc['prefix']==m['prefix'] and
         len(doc['rgb'])==len(set(doc['rgb']))==2 and all(host.base.valid(k) for k in doc['rgb']) and
         host.base.valid(doc['first_input']),'wrong or unverified sensor publication')
    if tag['mode']=='views_only':
        need(set(doc)=={'ticket','exclusive_at_end','prefix','rgb','first_input','prior_motion'} and
             doc['prior_motion']==old.existing()[m['prior_hold']]['replay'],'reissued or substituted hold')
        return old.outcome(old.existing()[m['prior_hold']]['physical'],m['goal'])
    d = dict(doc)
    d.pop('first_input')
    return old.check_receipt(dict(index=i,branch='hold'),dict(m,rgb=doc['rgb']),tag,d,chunk=10,trial=task(i)[0])


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    doc,pin = locked()
    print(pin,doc['assignment'],[len(slots(s)) for s in range(-1,SHARDS)])
    print(Counter(ticket(i)['mode'] for s in range(-1,SHARDS) for i in slots(s)))
    print(Counter((a['initial'],b['initial']) for a,b in zip(doc['anchors'][::2],doc['anchors'][1::2],strict=True)))
