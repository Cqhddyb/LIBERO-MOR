"""Freeze a two-by-two declaration contrast per trajectory. Never export the images."""
from __future__ import annotations

from functools import lru_cache
import gzip
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'codex-176-rua-tray-hybrid'))
import card176 as parent
from exam176 import PLAN, encode, live, model, need, room, sha, skill, wire, write

VERSION = 'tray-terminal-update-178-v1'
SOURCE = '484047cf38f977ec9d2142ec43a8d6538c6e44daad15eba8d182fc265fdadedd'


@lru_cache(None)
def evidence():
    data = gzip.decompress((parent.HERE/'episodes.json.gz').read_bytes())
    need(sha(data)==SOURCE and parent.checked()['ledger']==SOURCE,'unverified online panel')
    return json.loads(data)


def alternative(meta,destination,switch):
    """Only the initial receiver and the update can differ from the original query."""
    wire.text(meta)
    need(meta['stage']==3 and destination in ('p','r') and type(switch) is bool,'not a terminal contrast')
    item = wire.ORDERS.index(meta['instruction'])//2
    where = 'pr'.index(destination)^switch
    return dict(meta,instruction=wire.ORDERS[2*item+where],update=wire.UPDATES[switch])


def label(row,goal):
    p = row['physical']
    end = p['endpoint']
    term = p['process']['terminal']
    need(goal in skill.GOALS and row['goal'][0]==goal[0],'wrong package')
    codes = end['window'][list(skill.GOALS).index(goal)]
    need(re.fullmatch('[0-3]{10}',codes),'incomplete predicate window')
    native = all(int(c)&1 for c in codes)
    support = codes=='3'*10
    strict = native and not term['terminal_contact_steps']
    need(end['predicates'][goal] is native and end['supported'][goal] is support and strict==support,
         'conflicting placement evidence')
    if goal==row['goal']:
        need(strict is term['strict'],'original verdict mismatch')
    return strict


def question(i,r,destination,switch):
    row = r['row']
    d = row['online']['decisions'][3]
    meta = PLAN[i].meta(live.words(row)[:3],d['opening'])
    new = alternative(meta,destination,switch)
    visible = model.visible(new)
    text = sha(model.prompt(visible).encode())
    key = sha(encode([room.sim.PIN,room.MODEL,3,d['rgb'],text]))
    goal = row['goal'][0]+destination
    actual = goal==row['goal']
    need((actual and switch==row['switch'])==(new==meta),'incorrect equivalence construction')
    return dict(index=i,key=key,goal=goal,switch=switch,actual_goal=actual,online=(new==meta),
                truth=label(row,goal),meta=visible,prompt=text,rgb=d['rgb'])


def cells(records):
    need(len(records)==80,'missing trajectory')
    for i,r in enumerate(records):
        for dest in 'pr':
            for switch in (False,True):
                yield question(i,r,dest,switch)


def verify(q,pair,answer):
    model.verify(answer,3,q['meta'],q['rgb'],pair['legacy'])
    need(answer['reply']['query']==pair['query'] and answer['prompt']==q['prompt'],'mismatched visible packet')


def assemble(bindings):
    records = evidence()['records']
    catalog,known = {},{}
    slots = []
    for q in cells(records):
        key = q['key']
        i = q['index']
        pair = bindings[key]
        need(set(pair)=={'legacy','query'} and all(re.fullmatch('[a-f0-9]{64}',x) for x in pair.values()),
             'missing packet identity')
        desc = {k:q[k] for k in ('meta','prompt','rgb')}
        need(catalog.setdefault(key,desc)==desc,'ambiguous visible content')
        if q['online']:
            answer = records[i]['queries'][3]
            verify(q,pair,answer)
            need(key not in known,'duplicate online declaration')
            known[key] = i
        slots.append({k:q[k] for k in ('index','key','goal','switch','actual_goal','online','truth')})
    need(set(bindings)==set(catalog) and len(known)==80 and len(slots)==320 and
         all(len({v[k] for v in bindings.values()})==len(catalog) for k in ('legacy','query')),
         'query collision or unregistered input')
    # The ordering is reconstructed from slots, never from JSON dictionary order.
    todo = list(dict.fromkeys(x['key'] for x in slots if x['key'] not in known))
    pilot = list(dict.fromkeys(x['key'] for x in slots if x['index']<4 and x['key'] not in known))
    need(pilot==todo[:len(pilot)] and 0<len(pilot)<len(todo)<=240,'incorrect pilot')
    return dict(schema=VERSION,source=SOURCE,version=room.MODEL,policy=room.sim.PIN,bindings=bindings,
                slots=slots,known=known,todo=todo,pilot=len(pilot)),catalog


def packets(root):
    """Recompute both hashes from private final observations before the first new request."""
    bindings,payloads = {},{}
    for i,r in enumerate(evidence()['records']):
        raw = (root/f'{i:02d}.bin').read_bytes()
        d = r['queries'][3]
        need(sha(raw)==d['legacy'],'wrong private archive')
        original = model.packet(raw)
        need(sha(original)==d['reply']['query'],'different online packet')
        _,_,views = wire.unpack(raw)
        meta = json.loads(raw)['meta']
        need(live.rgb_pins(views)==d['rgb'] and meta==PLAN[i].meta(live.words(r['row'])[:3],
             r['row']['online']['decisions'][3]['opening']),'changed history, opening or RGB')
        for dest in 'pr':
            for change in (False,True):
                q = question(i,r,dest,change)
                trial = wire.pack(alternative(meta,dest,change),views)
                packet = model.packet(trial)
                need(q['online']==(raw==trial) and json.loads(packet)['meta']==q['meta'],'query transformation drift')
                pair = dict(legacy=sha(trial),query=sha(packet))
                need(bindings.setdefault(q['key'],pair)==pair,'equivalent prompt changed packet')
                payloads.setdefault(q['key'],packet)
    return assemble(bindings)[0],payloads


def locked():
    plan = skill.read(HERE/'freeze.json')
    expected,catalog = assemble(plan['bindings'])
    need(encode(expected)==encode(plan),'altered question set')
    return plan,catalog,sha(encode(plan))


if __name__=='__main__':
    if sys.argv[1:2]==['--freeze'] and len(sys.argv)==3:
        plan,_ = packets(Path(sys.argv[2]))
        write(HERE/'freeze.json',plan)
    plan,index,pin = locked()
    print(pin,'slots',len(plan['slots']),'unique',len(index),'pilot',plan['pilot'],'new',len(plan['todo']))
