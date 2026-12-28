"""Select both-single-strict opportunities independent of the native dual verdict."""
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-182-atlas-molmo-workspaces'))
import plan182 as second
from plan182 import reference as first, bank, components, encode, need, read, save, sha
import vla_diag_rua_ordered as host

SOURCES = {174:first,182:second}
CARDS = {174:'049bc61e574b37edec34ea92c9a8d035c5098f492cdfc98a026a8548260898b1',
         182:'b2dad1954c536fcce5068d60ef0bf90070c3373d3ab05e89d27e3f153a0d9618'}


def eligible(a,b):
    return all(r['physical']['process']['terminal']['strict'] is True for r in (a,b))


@lru_cache(None)
def population(panel):
    mod = SOURCES[panel]
    c = read(mod.HERE/'card.json',CARDS[panel])
    plan,keys,_,pin = mod.locked()
    need(c['complete'] and c['pending']==[] and c['plan']==pin and c['profile']==first.PROFILE and
         plan['horizon']==host.CHUNK and plan['identity']==first.locked()[0]['identity'],'parent drift')
    rows = {}
    for s in range(-1,8):
        data = (read(mod.HERE/'pilot.json') if s==-1 else
                json.loads(gzip.decompress((mod.HERE/f'shard{s}.json.gz').read_bytes())))
        need(sha(encode(data))==c['bindings'][str(s)],'unbound controls')
        for i,d in zip(mod.slots(s),data,strict=True):
            mod.check(i,d)
            need(i not in rows and d['result']['key']==keys[i][0],'wrong reference')
            rows[i] = d['result']
    need(len(rows)==len(keys),'partial source')
    return rows


def schedule():
    cases,arms,parents = [],[],set()
    for panel,mod in SOURCES.items():
        rows = population(panel)
        parents.update(r['key'] for r in rows.values())
        for i in range(len(rows)):
            if i%6<4:
                continue
            t,n,proof,h,key = mod.branch(i)
            atoms = t.goal.split('-')
            slots = [6*(i//6)+bank.ASSIGNMENTS.index(a) for a in atoms]
            if not eligible(*(rows[k] for k in slots)):
                continue
            controls = []
            for atom,k in zip(atoms,slots,strict=True):
                u,m,other,hand,parent = mod.branch(k)
                need(proof==other and h==hand and u.goal==atom and n==2*m==host.HORIZON,'different handover')
                x = rows[k]['physical']
                controls.append(dict(goal=atom,prompt=u.prompt,slot=k,parent=parent,commands=x['commands_sha256'],
                                     states=x['states_sha256'],end=x['end'],receipt=rows[k]['replay']))
            j = len(cases)
            cases.append(dict(panel=panel,slot=i,goal=t.goal,scene=t.scene_id,init=t.init,proof=sha(encode(h)),
                              native=key,baseline=rows[i]['replay'],components=controls))
            for k in (j%2,1-j%2):
                order = controls[::1-2*k]
                design = dict(protocol=host.PROTOCOL,dual=key,skills=[r['parent'] for r in order],
                              split=host.HALF,horizon=n,chunk=host.CHUNK,wall_ns=host.WALL_NS,profile=first.PROFILE)
                arms.append(dict(case=j,reverse=bool(k),key=sha(encode(design)),**design))
    keys = {a['key'] for a in arms}
    need(len(parents)==990 and len(keys)==len(arms)==22 and keys.isdisjoint(parents),'duplicate or missing key')
    return dict(cards={str(k):v for k,v in CARDS.items()},candidates=len(parents)//3,cases=cases,arms=arms,
                starts=len({j['proof'] for j in cases}))


@lru_cache(None)
def locked():
    plan = read(HERE/'plan.json')
    need(encode(plan)==encode(schedule()),'ordered roster drift')
    return plan,sha(encode(plan))


def branch(i):
    plan,pin = locked()
    need(type(i) is int and 0<=i<len(plan['arms']),'unregistered slot')
    arm = plan['arms'][i]
    case = plan['cases'][arm['case']]
    mod = SOURCES[case['panel']]
    t,budget,proof,h,key = mod.branch(case['slot'])
    parts = case['components'][::-1 if arm['reverse'] else 1]
    ticket = dict(slot=i,roster=pin,key=arm['key'])
    need(key==arm['dual'] and arm['skills']==[s['parent'] for s in parts] and budget==host.HORIZON,
         'swapped skills')
    return t,h,parts,ticket


def slots(s):
    need(type(s) is int and -1<=s<4,'unknown shard')
    return [2*j+k for j in ([0] if s==-1 else range(1+s,11,4)) for k in (0,1)]


if __name__=='__main__':
    if sys.argv[1:]==['--freeze']:
        save(HERE/'plan.json',schedule())
    doc,pin = locked()
    print(pin,doc['candidates'],len(doc['cases']),doc['starts'],len(doc['arms']))
    print([(x['panel'],x['slot'],x['scene'],x['goal']) for x in doc['cases']])
