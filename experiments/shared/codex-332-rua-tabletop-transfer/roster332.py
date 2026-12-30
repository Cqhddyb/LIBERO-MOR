"""Build the transfer input keys without loading 319 outcomes or any participant ledger."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[2]/'scripts'))
import vla_diag_rua_tabletop_participant as pilot
from vla_diag_rua_tabletop_participant import reference, panel, h, pin, need
from read321 import api

VIEWS = '53752805453ef025b3a78873ce85987eb5ad518f530dc300a1d0d10abd91d719'
TICKETS = '2d137df7d90c283993aeee0eb37f5bd58995609c6fc78c1850b6556b15e0170c'
INPUTS = 'ea69d4ecc4bdf3b57fa374c822a9d566239acb779900072ef7374cdcc01b29b3'
BLOCKS = 40
SIZE = 16


def ids(block):
    need(type(block) is int and 0<=block<BLOCKS,'invalid transfer block')
    return range(SIZE*block,SIZE*(block+1))


def original(q):
    row = {k:q[k] for k in ('slot','initial','goal','reset','prefix','handback','rgb')}
    return dict(row,instruction=h.instruction(q['objects'],q['goal']))


def make(ticket,frame,goal,index):
    objects = [obj.removeprefix('akita_').replace('_',' ') for obj in ticket['scene'].split('--')[2:]]
    need(frame['capture']==ticket['capture'] and frame['tick']==280 and frame['before']==ticket['handback']
         and len(objects)==2,'wrong observation or scene')
    user = h.instruction(objects,goal)
    messages = [api.prompt(user,f) for f in api.FIELDS]
    return dict(index=index,slot=ticket['slot'],initial=ticket['branch'],goal=goal,objects=objects,
                reset=ticket['reset'],prefix=ticket['source']['prefix'],handback=ticket['handback'],
                rgb=frame['rgb'],prompts=[h.sha(s.encode()) for s in messages],question=h.question(messages[0],frame['rgb']))


def check(questions,dev):
    need(pin(dev)==pilot.PANEL and pin([original(q) for q in questions])==INPUTS,'wrong panel or changed input')
    need(len(questions)==len({q['question'] for q in questions})==SIZE*BLOCKS and
         len({tuple(q['objects']) for q in questions})==44,'duplicate request or missing object pair')
    need({tuple(q['objects']) for q in questions}.isdisjoint(tuple(q['objects']) for q in dev),
         'pilot object pair reused')
    for key,n in [('slot',160),('reset',160),('prefix',320),('handback',320),('rgb',320),('question',640)]:
        values = {pin(q[key]) for q in questions}
        need(len(values)==n and values.isdisjoint(pin(q[key]) for q in dev),'overlap or missing '+key)
    for offset in range(0,len(questions),4):
        rows = questions[offset:offset+4]
        need(len({q['slot'] for q in rows})==1 and len({q['reset'] for q in rows})==1 and
             [(q['initial'],q['goal']) for q in rows]==[(x,y) for x in h.base.GOALS for y in h.base.GOALS],
             'missing or reordered contrast')
    for i,q in enumerate(questions):
        messages = [api.prompt(original(q)['instruction'],f) for f in api.FIELDS]
        need(type(q['index']) is int and q['index']==i and q['prompts']==[h.sha(s.encode()) for s in messages]
             and q['question']==h.question(messages[0],q['rgb']),'incorrect session index or question')


@lru_cache(None)
def inputs():
    tickets = reference.roster('rest',VIEWS)
    views = panel.read(reference.PARENT/'rest.json.gz')
    jobs = panel.read(reference.frames.SOURCE/'plan.json.gz')['jobs']
    need(pin(views)==VIEWS and pin(tickets)==TICKETS and len(tickets)==1280,'changed input roster')
    data = []
    for ticket,v in zip(tickets[::4],views,strict=True):
        job = jobs[ticket['source']['index']]
        need(ticket['slot']==job['slot'] and ticket['branch']==job['goal'] and ticket['reset']==job['reset'],
             'unbound reset')
        for goal in h.base.GOALS:
            data.append((make(ticket,v['views'][-1],goal,len(data)),ticket,job))
    check([q for q,_,_ in data],panel.panel())
    return data


def blocks(data):
    questions = [q for q,_,_ in data]
    check(questions,panel.panel())
    rows = []
    for b in range(BLOCKS):
        batch = [questions[i] for i in ids(b)]
        rows.append(dict(block=b,first=batch[0]['index'],last=batch[-1]['index'],
                         slots=[q['slot'] for q in batch[::4]],digest=pin(batch)))
    surfaces = Counter(ticket['scene'].split('--')[1] for _,ticket,_ in data[::4])
    need(surfaces==dict(main=44,kitchen=44,living=33,study=39),'surfaces changed')
    return dict(schema='rua-tabletop-transfer-inputs-v1',roster=pin(questions),source=INPUTS,
                positions=len(data),blocks=rows,resets_by_surface=dict(surfaces),views=VIEWS,tickets=TICKETS)
